"""Registration over the run's slot: the routes in an HTTP shell, the codes read from mail."""

import json
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import cast
from uuid import UUID

import httpx
from fastapi import FastAPI
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.cache.metrics import CacheMetrics
from gorbusha.core.cache.redis_cache import RedisCache
from gorbusha.core.config.sections import WebSettings
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.db.errors import HomeUnavailableError
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.core.web.app import HttpTelemetry, build_http_app
from gorbusha.features.identity.application.account_cards import AccountCards
from gorbusha.features.identity.application.authentication import TokenAuthenticator
from gorbusha.features.identity.application.deletion import Deletions, DeletionWindow
from gorbusha.features.identity.application.desktop import DesktopSignIn
from gorbusha.features.identity.application.devices import Devices
from gorbusha.features.identity.application.exports import Exports
from gorbusha.features.identity.application.native_me import NativeMe
from gorbusha.features.identity.application.passwords import Passwords, PasswordServices
from gorbusha.features.identity.application.profile import Profiles
from gorbusha.features.identity.application.registration import Registration, RegistrationServices
from gorbusha.features.identity.application.sessions import Sessions
from gorbusha.features.identity.application.sign_in import SignIn, SignInServices
from gorbusha.features.identity.application.verification import Verification
from gorbusha.features.identity.channels.http.deletion import build_deletion_router
from gorbusha.features.identity.channels.http.desktop import build_desktop_router
from gorbusha.features.identity.channels.http.devices import build_devices_router
from gorbusha.features.identity.channels.http.exports import build_export_router
from gorbusha.features.identity.channels.http.me import build_me_router
from gorbusha.features.identity.channels.http.passwords import build_password_router
from gorbusha.features.identity.channels.http.registration import build_registration_router
from gorbusha.features.identity.channels.http.sessions import SessionRoutes, build_session_router
from gorbusha.features.identity.contracts import ADMIN_GATE, AUTHENTICATOR, IDENTITY_EVENTS
from gorbusha.features.identity.domain.company import CompanyFacts
from gorbusha.features.identity.domain.social import Provider
from gorbusha.features.identity.infrastructure.account_markers import AccountMarkers
from gorbusha.features.identity.infrastructure.captcha import Captcha, CaptchaOff
from gorbusha.features.identity.infrastructure.consents import ConsentJournal
from gorbusha.features.identity.infrastructure.desktop_codes import DesktopCodes
from gorbusha.features.identity.infrastructure.directory import Directory
from gorbusha.features.identity.infrastructure.password_hasher import PasswordHasher
from gorbusha.features.identity.infrastructure.registration_routes import RegistrationRoutes
from gorbusha.features.identity.infrastructure.sign_in_failures import SignInFailures
from gorbusha.features.identity.infrastructure.social.base import SocialProvider
from gorbusha.features.identity.infrastructure.token_codec import TokenCodec
from gorbusha.features.workspaces.application.registration_accounts import (
    RegistrationAccountsService,
)
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    REGISTRATION_ACCOUNTS,
    AccountKind,
    CompanyDetails,
    CreatedAccount,
)
from gorbusha.features.workspaces.contracts.events import (
    MemberJoined,
    WorkspaceCreated,
)
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from tests.core.email.bench import mail_bench
from tests.features.identity.admin_bench import admin_access, admin_routers
from tests.features.identity.passwordless_bench import (
    COOKIES,
    DIRECTORY_KEY,
    SIGNING_KEYS,
    passwordless_routers,
)
from tests.harness.connections import fetch_rows
from tests.harness.run_slot import RunSlot

TEST_ROUNDS = 4
# Пароль формы по умолчанию: проходит правило длины.
SAMPLE_WORDS = "correct horse battery"
# Почтовый сервер тестам не нужен: письма только пишутся в базу и читаются оттуда.
UNUSED_SMTP_PORT = 9
# Адрес клиента по умолчанию у ASGITransport httpx.
DEFAULT_CLIENT = ("127.0.0.1", 123)
# Действующий ИНН ПАО Сбербанк: контрольная сумма сходится.
SAMPLE_INN = "7707083893"


class StubCompanyLookup:
    """DaData's answer for the sample INN, without the network."""

    async def lookup(self, inn: str) -> CompanyFacts:
        """The sample company for 10 digits, the sample entrepreneur for 12."""
        individual = len(inn) == 12
        return CompanyFacts(
            name="ИП Иванов И.И." if individual else "ПАО Сбербанк",
            legal_name=(
                "Индивидуальный предприниматель Иванов Иван Иванович"
                if individual
                else "Публичное акционерное общество «Сбербанк России»"
            ),
            inn=inn,
            kpp="" if individual else "773601001",
            ogrn="304500116000157" if individual else "1027700132195",
            address="г Москва, ул Вавилова, д 19",
            city="Москва",
            phone="",
            email="",
            contact_name="" if individual else "Греф Герман Оскарович",
            status="ACTIVE",
            legal=not individual,
        )


@dataclass(frozen=True, slots=True)
class RegistrationBench:
    """The HTTP client of identity's routes and what tests inspect."""

    http: httpx.AsyncClient
    services: RegistrationServices
    key_ring: FernetKeyRing
    sessions: Sessions
    codec: TokenCodec
    markers: AccountMarkers
    app: FastAPI


class NoopRegistrationAccounts:
    """A registration without workspaces tables; identity's tests only need the port."""

    async def create(  # noqa: PLR0913, PLR0917 — the port's signature
        self,
        session: object,
        user_id: UUID,
        account_id: UUID,
        kind: AccountKind,
        company: CompanyDetails,
        status: str = "pending",
    ) -> CreatedAccount:
        del session, user_id, kind, company, status
        return CreatedAccount(account_id, "company")

    async def provision(
        self,
        home: Home,
        account: CreatedAccount,
        user_id: UUID,
        name: str,
        kind: AccountKind,
    ) -> None:
        del home, account, user_id, name, kind

    async def registered(self, inn: str) -> bool:
        del inn
        return False

    async def activate(self, home: Home, user_id: UUID, account_id: UUID, plan_id: UUID) -> None:
        del home, user_id, account_id, plan_id


class EuUnreachable:
    """Transactions whose EU home does not answer; the Russian home works."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    def begin(self, scope: TenancyScope, *, read_only: bool = False) -> object:
        """Refuse the EU home as an outage would."""
        if scope.home is Home.EU:
            raise HomeUnavailableError(Home.EU)
        return self._transactions.begin(scope, read_only=read_only)


@dataclass(frozen=True, slots=True)
class BenchOptions:
    """What a test changes in the bench: an EU outage, a captcha, provider doubles, telemetry."""

    directory_transactions: Callable[[HomeTransactions], HomeTransactions] | None = None
    captcha: Captcha | None = None
    providers: Mapping[Provider, SocialProvider] = field(default_factory=dict)
    objects: Mapping[Home, ObjectStorage] = field(default_factory=dict)
    # Метрики и трейсы приложения стенда: тест приватности читает их; по умолчанию — свои, немые.
    telemetry: HttpTelemetry | None = None
    client: tuple[str, int] = DEFAULT_CLIENT
    # Реестр не настроен или не отвечает: поиск по ИНН отвечает 503.
    company_unavailable: bool = False
    # Заводить ли настоящий аккаунт: тестам входа и профиля он не нужен.
    create_account: bool = False


@asynccontextmanager
async def registration_bench(
    transactions: HomeTransactions,
    valkey: Redis,
    cache: Redis,
    options: BenchOptions | None = None,
) -> AsyncIterator[RegistrationBench]:
    """Identity's routes over the slot, with the captcha off and cheap hashing by default."""
    chosen = options or BenchOptions()
    directory_transactions, captcha = chosen.directory_transactions, chosen.captcha
    telemetry = chosen.telemetry or HttpTelemetry(
        CollectorRegistry(), TracerProvider(shutdown_on_exit=False)
    )
    registry = telemetry.registry
    mail = mail_bench(transactions, UNUSED_SMTP_PORT)
    directory_access = (
        directory_transactions(transactions) if directory_transactions else transactions
    )
    kv_metrics = KeyValueMetrics(registry)
    limiter = RateLimiter(valkey, kv_metrics)
    hasher = PasswordHasher(TEST_ROUNDS, workers=2)
    outbox = EventOutbox(EventTypes([*IDENTITY_EVENTS, WorkspaceCreated, MemberJoined]))
    company = None if chosen.company_unavailable else StubCompanyLookup()
    ports = PortDirectory()
    services = RegistrationServices(
        transactions=transactions,
        directory=Directory(directory_access, RedisCache(cache, CacheMetrics(registry))),
        routes=RegistrationRoutes(valkey),
        hasher=hasher,
        email=mail.port,
        captcha=captcha or CaptchaOff(),
        limiter=limiter,
        directory_key=DIRECTORY_KEY,
        company=company,
        ports=ports,
    )
    codec = TokenCodec(SIGNING_KEYS)
    sessions = Sessions(
        transactions, services.directory, codec,
        SIGNING_KEYS[0].secret.get_secret_value().encode(), DeletionWindow(outbox),
    )  # fmt: skip
    markers = AccountMarkers(valkey)
    admin = await admin_access(valkey, hasher, limiter)
    accounts = (
        RegistrationAccountsService(transactions, outbox, WorkspaceAuditLog(), ports)
        if chosen.create_account
        else NoopRegistrationAccounts()
    )
    ports.install(
        [
            AUTHENTICATOR.bind(TokenAuthenticator(codec, services.directory, markers)),
            ADMIN_GATE.bind(admin),
            ACCOUNT_READER.bind(AccountDirectory()),
            REGISTRATION_ACCOUNTS.bind(accounts),
        ]
    )
    sign_in = SignIn(
        SignInServices(
            transactions=transactions, directory=services.directory, routes=services.routes,
            hasher=hasher, captcha=captcha or CaptchaOff(), failures=SignInFailures(valkey),
            sessions=sessions, directory_key=DIRECTORY_KEY,
        )
    )  # fmt: skip
    passwords = Passwords(
        PasswordServices(
            transactions=transactions, directory=services.directory, hasher=hasher,
            email=mail.port, captcha=captcha or CaptchaOff(), limiter=limiter, markers=markers,
            outbox=outbox, sessions=sessions, directory_key=DIRECTORY_KEY,
            reset_page="https://gorbusha.example/app/reset",
        )
    )  # fmt: skip
    profiles = Profiles(transactions, ConsentJournal(), chosen.objects, outbox)
    routers = [
        build_me_router(profiles, AccountCards(transactions, ports), ports),
        build_registration_router(
            Registration(services),
            Verification(services, outbox, sessions),
            limiter,
            COOKIES,
        ),
        build_session_router(
            SessionRoutes(
                sign_in=sign_in,
                sessions=sessions,
                me=NativeMe(transactions, ports, profiles),
                ports=ports,
                limiter=limiter,
                cookies=COOKIES,
            )
        ),
        build_password_router(passwords, ports, limiter, COOKIES),
        build_desktop_router(
            DesktopSignIn(transactions, DesktopCodes(valkey), sessions), ports, limiter
        ),
        build_devices_router(Devices(transactions, markers, outbox), ports),
        build_export_router(Exports(transactions, chosen.objects), ports, limiter),
        *admin_routers(
            transactions,
            (services.directory, DIRECTORY_KEY),
            (markers, outbox),
            (admin, limiter, ports, hasher),
        ),
        build_deletion_router(
            Deletions(transactions, markers, outbox, mail.port), ports, limiter, COOKIES
        ),
        *passwordless_routers(
            transactions,
            valkey,
            (services.directory, sessions),
            (chosen.providers, captcha or CaptchaOff(), mail.port),
        ),
    ]
    app = build_http_app(WebSettings.model_validate({}), telemetry, routers)
    transport = httpx.ASGITransport(app=app, client=chosen.client)
    try:
        async with httpx.AsyncClient(
            transport=transport, base_url="https://gorbusha.example"
        ) as http:
            yield RegistrationBench(http, services, mail.key_ring, sessions, codec, markers, app)
    finally:
        hasher.close()


def eu_unreachable(transactions: HomeTransactions) -> HomeTransactions:
    """The directory's transactions with the EU home out of reach."""
    return cast("HomeTransactions", EuUnreachable(transactions))


async def mailed_codes(run_slot: RunSlot, key_ring: FernetKeyRing, home: Home) -> list[str]:
    """The registration codes mailed from a home, oldest first."""
    rows = await fetch_rows(
        run_slot.claimed.connections[home],
        "SELECT secrets FROM email_messages WHERE template = 'identity.registration_code' "
        "ORDER BY created_at, id",
    )
    return [json.loads(key_ring.decrypt(row["secrets"]))["code"] for row in rows]


def form(email: str, country: str = "RU", password: str | None = None) -> dict[str, object]:
    """A registration form that passes every rule."""
    return {
        "email": email,
        "password": password or SAMPLE_WORDS,
        "full_name": "Anna Petrova",
        "account_kind": "store",
        "inn": SAMPLE_INN,
        "phone": "+7 (999) 000-00-00",
        "country": country,
        "language": "ru",
        "consents": {"personal_data": True, "cross_border": True, "marketing": False},
    }


async def register(http: httpx.AsyncClient, body: dict[str, object]) -> UUID:
    """Start a registration and return its id."""
    response = await http.post("/v1/auth/register", json=body)
    assert response.status_code == 202, response.text
    return UUID(response.json()["registration_id"])
