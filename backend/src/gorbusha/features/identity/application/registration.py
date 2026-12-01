"""Starting a registration and resending its code (ADR 0045 point 3; identity plan §3.6).

The answer never tells whether an address is taken: a taken address gets the same 202, a
decoy id and the same time spent hashing, and its owner gets a warning by mail instead
of a code. A new registration is a row in the home of the country the person chose, with
its code mailed in the same transaction; Valkey learns only the route to that row.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from typing import Final, Protocol
from uuid import UUID

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.email.messages import EmailKind, OutgoingEmail
from gorbusha.core.email.port import EmailPort
from gorbusha.core.i18n.locales import normalize_language
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.application import registration_errors as errors
from gorbusha.features.identity.application.routing import route_of, route_registration
from gorbusha.features.identity.domain.company import (
    CompanyError,
    CompanyFacts,
    InvalidInnError,
    check_company,
    normalize_inn,
)
from gorbusha.features.identity.domain.directory import email_hmac
from gorbusha.features.identity.domain.emails import (
    InvalidEmailError,
    NormalizedEmail,
    is_disposable,
    normalize_email,
)
from gorbusha.features.identity.domain.homes import (
    CountryCode,
    InvalidCountryError,
    home_for_country,
)
from gorbusha.features.identity.domain.passwords import new_password_problem
from gorbusha.features.identity.domain.phone import PhoneError, normalize_phone
from gorbusha.features.identity.domain.profile import browser_timezone
from gorbusha.features.identity.domain.registration import (
    MAX_RESENDS,
    PENDING_LIFETIME,
    RESEND_INTERVAL,
    DirectoryState,
    RegistrationConsents,
    code_hash,
    new_code,
)
from gorbusha.features.identity.emails.registration_attempt import REGISTRATION_ATTEMPT_KEY
from gorbusha.features.identity.emails.registration_code import REGISTRATION_CODE_KEY
from gorbusha.features.identity.infrastructure.captcha import Captcha
from gorbusha.features.identity.infrastructure.dadata import (
    DadataNotFoundError,
    DadataUnavailableError,
)
from gorbusha.features.identity.infrastructure.directory import Directory
from gorbusha.features.identity.infrastructure.password_hasher import PasswordHasher
from gorbusha.features.identity.infrastructure.records import PendingRegistration
from gorbusha.features.identity.infrastructure.registration_routes import RegistrationRoutes
from gorbusha.features.workspaces.contracts import REGISTRATION_ACCOUNTS, AccountKind

# Не больше трёх регистраций одного адреса в час: защита чужого ящика от потока писем.
PER_ADDRESS: Final = RateLimit("identity.register_address", 3, timedelta(hours=1), 3)
# Владельцу занятого адреса предупреждение не шлём, если вход в аккаунт закрыт навсегда.
SILENT_STATES: Final = frozenset({DirectoryState.BANNED})


class CompanyLookup(Protocol):
    """The registry lookup a registration uses to resolve the company behind an INN."""

    async def lookup(self, inn: str) -> CompanyFacts:
        """The legal entity or its registry refusal."""
        ...


@dataclass(frozen=True, slots=True)
class ClientFacts:
    """Who sent the request, for the consent journal, the sign-in log and the captcha."""

    address: str
    user_agent: str | None

    @property
    def ip(self) -> str | None:
        """The address when it is an IP address; None for a client without one."""
        try:
            return str(ip_address(self.address))
        except ValueError:
            return None


@dataclass(frozen=True, slots=True)
class RegistrationForm:
    """The registration form, as the person filled it."""

    email: str
    password: str
    full_name: str
    account_kind: str
    inn: str
    phone: str
    country: str
    language: str
    consents: RegistrationConsents
    captcha_token: str | None
    # Пояс браузера: неизвестный отбрасывается, а не отклоняет регистрацию.
    timezone: str | None = None


@dataclass(frozen=True, slots=True)
class RegistrationStarted:
    """The id the browser keeps to confirm the code, and when it may ask for another."""

    registration_id: UUID
    resend_after: timedelta


@dataclass(frozen=True, slots=True)
class RegistrationServices:
    """What registration works with, built once per process."""

    transactions: HomeTransactions
    directory: Directory
    routes: RegistrationRoutes
    hasher: PasswordHasher
    email: EmailPort
    captcha: Captcha
    limiter: RateLimiter
    directory_key: bytes
    company: CompanyLookup | None
    ports: PortDirectory


class Registration:
    """Start a registration; resend its code."""

    def __init__(self, services: RegistrationServices) -> None:
        self._services = services

    async def start(self, form: RegistrationForm, client: ClientFacts) -> RegistrationStarted:
        """Check the form, then mail a code to a free address or a warning to a taken one."""
        services = self._services
        if not await services.captcha.passed(form.captcha_token, client.address):
            raise errors.captcha_failed()
        email, home, language = _checked(form)
        phone = _phone(form.phone)
        company = await self.company(form.inn)
        address_hmac = email_hmac(services.directory_key, email)
        decision = await services.limiter.check(PER_ADDRESS, address_hmac.hex())
        if not decision.allowed:
            raise errors.resend_refused(
                "too_many_registrations", int(decision.retry_after.total_seconds()) + 1
            )
        holder = await services.directory.find_fresh(address_hmac)
        # Адрес стёртого аккаунта свободен: заявка заменит его строку каталога.
        if holder is not None and holder.state is not DirectoryState.DELETED:
            if holder.state not in SILENT_STATES:
                await self._warn_owner(email.value, holder.home, holder.user_id, language)
            raise errors.email_registered()
        password_hash = await services.hasher.hash(form.password)
        registration_id = new_id()
        code = new_code()
        await route_registration(services.routes, registration_id, address_hmac, home)
        now = datetime.now(UTC)
        async with services.transactions.begin(TenancyScope(home)) as session:
            session.add(
                PendingRegistration(
                    id=registration_id, email=email.value, email_hmac=address_hmac,
                    password_hash=password_hash, full_name=form.full_name.strip(),
                    account_kind=form.account_kind, inn=company.inn,
                    company_name=company.name, legal_name=company.legal_name,
                    kpp=company.kpp, ogrn=company.ogrn,
                    company_address=company.address, company_city=company.city,
                    company_phone=phone, country=form.country, language=language,
                    timezone=browser_timezone(form.timezone),
                    consent_cross_border=form.consents.cross_border,
                    consent_marketing=form.consents.marketing, consent_ip=client.ip,
                    consent_user_agent=client.user_agent,
                    code_hash=code_hash(registration_id, code),
                    last_sent_at=now, expires_at=now + PENDING_LIFETIME,
                )
            )  # fmt: skip
            await services.email.enqueue(session, _code_email(email.value, language, code))
        return RegistrationStarted(registration_id, RESEND_INTERVAL)

    async def resend(self, registration_id: UUID) -> RegistrationStarted:
        """A new code for a live registration: three at most, a minute apart."""
        services = self._services
        route = await route_of(services.routes, registration_id)
        if route is None:
            raise errors.invalid_code()
        home, address_hmac = route
        now = datetime.now(UTC)
        async with services.transactions.begin(TenancyScope(home)) as session:
            pending = await session.get(PendingRegistration, registration_id, with_for_update=True)
            if pending is None or pending.expires_at <= now:
                raise errors.invalid_code()
            if pending.resends >= MAX_RESENDS:
                raise errors.resend_refused(
                    "too_many_resends", int(PENDING_LIFETIME.total_seconds())
                )
            wait = pending.last_sent_at + RESEND_INTERVAL - now
            if wait > timedelta(0):
                raise errors.resend_refused("resend_too_soon", int(wait.total_seconds()) + 1)
            code = new_code()
            pending.code_hash = code_hash(registration_id, code)
            pending.resends += 1
            pending.last_sent_at = now
            pending.expires_at = now + PENDING_LIFETIME
            await services.email.enqueue(
                session, _code_email(pending.email, pending.language, code)
            )
        await route_registration(services.routes, registration_id, address_hmac, home)
        return RegistrationStarted(registration_id, RESEND_INTERVAL)

    async def company(self, inn: str) -> CompanyFacts:
        """The registry's company, refusing one already registered or unavailable."""
        services = self._services
        try:
            company = await lookup_company(services.company, inn)
        except DadataNotFoundError as error:
            raise errors.invalid("company_not_found") from error
        except DadataUnavailableError as error:
            raise errors.company_unavailable() from error
        if await services.ports.get(REGISTRATION_ACCOUNTS).registered(company.inn):
            raise errors.inn_registered()
        return company

    async def _warn_owner(self, address: str, home: Home, user_id: UUID, language: str) -> None:
        # Письмо пишется в доме аккаунта: адрес и так там, через границу ничего не идёт.
        async with self._services.transactions.begin(TenancyScope(home, user_id)) as session:
            await self._services.email.enqueue(
                session,
                OutgoingEmail(
                    recipient=address, kind=EmailKind.ACCOUNT,
                    template=REGISTRATION_ATTEMPT_KEY, locale=language, user_id=user_id,
                ),
            )  # fmt: skip


async def lookup_company(lookup: CompanyLookup | None, inn: str) -> CompanyFacts:
    if lookup is None:
        raise errors.company_unavailable()
    try:
        company = await lookup.lookup(normalize_inn(inn))
        check_company(company)
    except CompanyError as error:
        raise errors.invalid(error.problem.value) from error
    except InvalidInnError as error:
        raise errors.invalid("inn_invalid") from error
    return company


def _phone(value: str) -> str:
    try:
        return normalize_phone(value)
    except PhoneError as error:
        raise errors.invalid(error.problem.value) from error


def _checked(form: RegistrationForm) -> tuple[NormalizedEmail, Home, str]:
    try:
        email = normalize_email(form.email)
        country = CountryCode(form.country)
    except InvalidEmailError as error:
        raise errors.invalid("invalid_email") from error
    except InvalidCountryError as error:
        raise errors.invalid("invalid_country") from error
    if is_disposable(email):
        raise errors.disposable_domain()
    try:
        AccountKind(form.account_kind)
    except ValueError as error:
        raise errors.invalid("account_kind_invalid") from error
    problem = new_password_problem(form.password)
    if problem is not None:
        raise errors.invalid(problem.value)
    home = home_for_country(country)
    consent_problem = form.consents.problem(home)
    if consent_problem is not None:
        raise errors.invalid(consent_problem.value)
    language = normalize_language(form.language)
    if language is None:
        raise errors.invalid("unsupported_language")
    return email, home, language


def _code_email(address: str, language: str, code: str) -> OutgoingEmail:
    minutes = int(PENDING_LIFETIME.total_seconds() // 60)
    return OutgoingEmail(
        recipient=address, kind=EmailKind.ACCOUNT, template=REGISTRATION_CODE_KEY,
        locale=language, params={"minutes": minutes}, secrets={"code": code},
    )  # fmt: skip
