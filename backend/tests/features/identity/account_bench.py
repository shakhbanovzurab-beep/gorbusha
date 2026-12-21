"""Identity over the run's slot: the routes in an HTTP shell, accounts opened as the admin does."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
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
from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.email.port import EmailPort
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.core.web.app import HttpTelemetry, build_http_app
from gorbusha.features.identity.application.account_cards import AccountCards
from gorbusha.features.identity.application.admin_accounts import AccountOpening, AdminAccounts
from gorbusha.features.identity.application.appearance import Appearances
from gorbusha.features.identity.application.authentication import TokenAuthenticator
from gorbusha.features.identity.application.deletion import Deletions, DeletionWindow
from gorbusha.features.identity.application.desktop import DesktopSignIn
from gorbusha.features.identity.application.devices import Devices
from gorbusha.features.identity.application.exports import Exports
from gorbusha.features.identity.application.native_me import NativeMe
from gorbusha.features.identity.application.passwords import Passwords, PasswordServices
from gorbusha.features.identity.application.profile import Profiles
from gorbusha.features.identity.application.sessions import Sessions
from gorbusha.features.identity.application.sign_in import SignIn, SignInServices
from gorbusha.features.identity.channels.http.appearance import build_appearance_router
from gorbusha.features.identity.channels.http.deletion import build_deletion_router
from gorbusha.features.identity.channels.http.desktop import build_desktop_router
from gorbusha.features.identity.channels.http.devices import build_devices_router
from gorbusha.features.identity.channels.http.exports import build_export_router
from gorbusha.features.identity.channels.http.me import build_me_router
from gorbusha.features.identity.channels.http.passwords import build_password_router
from gorbusha.features.identity.channels.http.sessions import SessionRoutes, build_session_router
from gorbusha.features.identity.contracts import ADMIN_GATE, AUTHENTICATOR, IDENTITY_EVENTS
from gorbusha.features.identity.infrastructure.account_markers import AccountMarkers
from gorbusha.features.identity.infrastructure.captcha import Captcha, CaptchaAction, CaptchaOff
from gorbusha.features.identity.infrastructure.consents import ConsentJournal
from gorbusha.features.identity.infrastructure.desktop_codes import DesktopCodes
from gorbusha.features.identity.infrastructure.directory import Directory
from gorbusha.features.identity.infrastructure.password_hasher import PasswordHasher
from gorbusha.features.identity.infrastructure.token_codec import TokenCodec
from gorbusha.features.mail.contracts import MAILBOX_PROVISIONER, MailboxProvisioner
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
from gorbusha.features.workspaces.contracts.events import MemberJoined, WorkspaceCreated
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from tests.core.email.bench import mail_bench
from tests.features.identity.admin_bench import admin_access, admin_routers
from tests.features.identity.bench_keys import COOKIES, DIRECTORY_KEY, SIGNING_KEYS
from tests.support.unused_objects import UNUSED_OBJECTS

TEST_ROUNDS = 4
# Пароль аккаунтов стенда по умолчанию: проходит правило длины.
SAMPLE_WORDS = "correct horse battery"
# Почтовый сервер тестам не нужен: письма только пишутся в базу и читаются оттуда.
UNUSED_SMTP_PORT = 9
# Адрес клиента по умолчанию у ASGITransport httpx.
DEFAULT_CLIENT = ("127.0.0.1", 123)


@dataclass(frozen=True, slots=True)
class AccountBench:
    """The HTTP client of identity's routes and what tests inspect."""

    http: httpx.AsyncClient
    directory: Directory
    email: EmailPort
    accounts: AdminAccounts
    sessions: Sessions
    codec: TokenCodec
    markers: AccountMarkers
    app: FastAPI
    # Аккаунты, чьё стирание администратор поставил в очередь.
    erasures: list[UUID]


class NoopRegistrationAccounts:
    """Accounts without workspaces tables; identity's tests only need the port."""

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
        account: CreatedAccount,
        user_id: UUID,
        name: str,
        kind: AccountKind,
        mailbox: str | None = None,
    ) -> None:
        del account, user_id, name, kind, mailbox

    async def activate(self, user_id: UUID, account_id: UUID, plan_id: UUID) -> None:
        del user_id, account_id, plan_id


class OnlyOk:
    """A captcha that passes the token `ok` alone."""

    async def passed(self, token: str | None, remote_address: str, action: CaptchaAction) -> bool:
        del remote_address, action
        return token == "ok"


class DirectoryUnreachable:
    """Transactions whose database does not answer, as an outage would."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    def begin(self, scope: TenancyScope, *, read_only: bool = False) -> object:
        """Refuse every transaction as an outage would."""
        del read_only
        raise DatabaseUnavailableError()


@dataclass(frozen=True, slots=True)
class BenchOptions:
    """What a test changes in the bench: a directory outage, a captcha, telemetry."""

    directory_transactions: Callable[[Transactions], Transactions] | None = None
    captcha: Captcha | None = None
    objects: ObjectStorage = UNUSED_OBJECTS
    # Метрики и трейсы приложения стенда: тест приватности читает их; по умолчанию — свои, немые.
    telemetry: HttpTelemetry | None = None
    client: tuple[str, int] = DEFAULT_CLIENT
    # Заводить ли настоящий аккаунт: тестам входа и профиля он не нужен.
    create_account: bool = False
    # Почта аккаунтов: подделка провайдера; None — на стенде почты нет.
    mailboxes: MailboxProvisioner | None = None


@asynccontextmanager
async def account_bench(
    transactions: Transactions,
    valkey: Redis,
    cache: Redis,
    options: BenchOptions | None = None,
) -> AsyncIterator[AccountBench]:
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
    ports = PortDirectory()
    directory = Directory(directory_access, RedisCache(cache, CacheMetrics(registry)))
    codec = TokenCodec(SIGNING_KEYS)
    sessions = Sessions(
        transactions, codec, SIGNING_KEYS[0].secret.get_secret_value().encode(),
        DeletionWindow(outbox),
    )  # fmt: skip
    markers = AccountMarkers(valkey)
    erasures: list[UUID] = []
    admin = await admin_access(valkey, hasher, (limiter, captcha or CaptchaOff()))
    accounts = (
        RegistrationAccountsService(transactions, outbox, WorkspaceAuditLog(), ports)
        if chosen.create_account
        else NoopRegistrationAccounts()
    )
    ports.install(
        [
            AUTHENTICATOR.bind(TokenAuthenticator(codec, markers)),
            ADMIN_GATE.bind(admin),
            ACCOUNT_READER.bind(AccountDirectory()),
            REGISTRATION_ACCOUNTS.bind(accounts),
            *([MAILBOX_PROVISIONER.bind(chosen.mailboxes)] if chosen.mailboxes else []),
        ]
    )
    sign_in = SignIn(
        SignInServices(
            transactions=transactions, directory=directory, hasher=hasher,
            captcha=captcha or CaptchaOff(),
            sessions=sessions, directory_key=DIRECTORY_KEY,
        )
    )  # fmt: skip
    passwords = Passwords(
        PasswordServices(
            transactions=transactions, hasher=hasher, markers=markers, outbox=outbox,
            sessions=sessions,
        )
    )  # fmt: skip
    profiles = Profiles(transactions, ConsentJournal(), chosen.objects, outbox)
    routers = [
        build_me_router(profiles, AccountCards(transactions, ports), ports),
        build_appearance_router(Appearances(transactions), ports, limiter),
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
            (directory, DIRECTORY_KEY),
            (markers, outbox, erasures),
            (admin, limiter, ports, hasher),
            passwords,
        ),
        build_deletion_router(
            Deletions(transactions, markers, outbox, (mail.port, hasher)), ports, limiter, COOKIES
        ),
    ]
    app = build_http_app(WebSettings.model_validate({}), telemetry, routers)
    transport = httpx.ASGITransport(app=app, client=chosen.client)
    try:
        async with httpx.AsyncClient(
            transport=transport, base_url="https://gorbusha.example"
        ) as http:
            opener = AdminAccounts(transactions, directory, hasher, DIRECTORY_KEY, outbox, ports)
            yield AccountBench(
                http, directory, mail.port, opener, sessions, codec, markers, app, erasures
            )  # fmt: skip
    finally:
        hasher.close()


def directory_unreachable(transactions: Transactions) -> Transactions:
    """The directory's transactions with the database out of reach."""
    return cast("Transactions", DirectoryUnreachable(transactions))


async def open_account(
    bench: AccountBench,
    email: str,
    password: str = SAMPLE_WORDS,
    full_name: str = "Anna Petrova",
) -> UUID:
    """Open a store account as the admin does; the person's id."""
    opening = AccountOpening(
        kind=AccountKind.STORE, email=email, password=password, full_name=full_name,
        company_name="Store",
    )  # fmt: skip
    return (await bench.accounts.open(opening)).user_id
