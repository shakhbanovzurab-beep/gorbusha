"""Signing in with an address and a password (§11 flow 4; ADR 0045 points 1, 4).

The directory names the database (cached, the last copy during an EU outage), the account is
read there, the password is checked outside any transaction, and the session is written
in one transaction with the sign-in log and the last sign-in time. An unknown address
spends a decoy check and answers like a wrong password. The exact reason a correct
password does not open an account (banned, frozen, disabled) is told only after the
password proved the person (draft commit 7088cc3b4). Every attempt first passes the
Turnstile captcha, for every client (ADR 0095).
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.application import native_errors
from gorbusha.features.identity.application.client_facts import ClientFacts
from gorbusha.features.identity.application.sessions import IssuedTokens, Sessions
from gorbusha.features.identity.domain.accounts import AccountState, sign_in_refusal
from gorbusha.features.identity.domain.directory import NOT_ACCOUNTS, email_hmac
from gorbusha.features.identity.domain.emails import InvalidEmailError, normalize_email
from gorbusha.features.identity.domain.sessions import ClientKind
from gorbusha.features.identity.infrastructure.captcha import Captcha, CaptchaAction
from gorbusha.features.identity.infrastructure.directory import Directory, DirectoryRecord
from gorbusha.features.identity.infrastructure.password_hasher import PasswordHasher
from gorbusha.features.identity.infrastructure.records import User
from gorbusha.features.identity.infrastructure.session_records import LoginEvent


@dataclass(frozen=True, slots=True)
class SignInAttempt:
    """What the client sent and where from."""

    email: str
    password: str
    captcha_token: str | None
    kind: ClientKind
    client: ClientFacts


@dataclass(frozen=True, slots=True)
class SignInServices:
    """What sign-in works with."""

    transactions: Transactions
    directory: Directory
    hasher: PasswordHasher
    captcha: Captcha
    sessions: Sessions
    directory_key: bytes


class SignIn:
    """Sign a person in and open a refresh family for the client."""

    def __init__(self, services: SignInServices) -> None:
        self._services = services

    async def sign_in(self, attempt: SignInAttempt) -> IssuedTokens:
        """The session of a correct password, or the draft's 400, 401 or 403."""
        services = self._services
        # Капча — на каждом входе и прежде всего: без токена bcrypt даже не запускается (ADR 0095).
        if not await services.captcha.passed(
            attempt.captcha_token, attempt.client.address, CaptchaAction.SIGN_IN
        ):
            raise native_errors.captcha_failed()
        try:
            email = normalize_email(attempt.email)
        except InvalidEmailError as error:
            await services.hasher.verify(attempt.password, None)
            raise native_errors.unauthorized("invalid_credentials") from error
        address_hmac = email_hmac(services.directory_key, email)
        record = await services.directory.find(address_hmac)
        user = await self._account(record)
        if user is None or record is None:
            await services.hasher.verify(attempt.password, None)
            raise native_errors.unauthorized("invalid_credentials")
        if not await services.hasher.verify(attempt.password, user.password_hash):
            await self._log(user.id, "wrong_password", attempt)
            raise native_errors.unauthorized("invalid_credentials")
        refusal = sign_in_refusal(AccountState(user.state))
        if refusal is not None:
            await self._log(user.id, "blocked", attempt)
            raise native_errors.refused(refusal)
        async with services.transactions.begin(TenancyScope(user.id)) as session:
            account = await session.get(User, user.id, with_for_update=True)
            if account is None:
                raise native_errors.unauthorized("invalid_credentials")
            account.last_login_at = datetime.now(UTC)
            self._add_log(session, account.id, "success", attempt)
            return await services.sessions.open(session, account, attempt.kind, attempt.client)

    async def _account(self, record: DirectoryRecord | None) -> User | None:
        # Адрес без записанного аккаунта — ещё не аккаунт, стёртый — уже не аккаунт.
        if record is None or record.state in NOT_ACCOUNTS:
            return None
        scope = TenancyScope(record.user_id)
        async with self._services.transactions.begin(scope, read_only=True) as session:
            return await session.get(User, record.user_id)

    async def _log(self, user_id: UUID, outcome: str, attempt: SignInAttempt) -> None:
        async with self._services.transactions.begin(TenancyScope(user_id)) as session:
            self._add_log(session, user_id, outcome, attempt)

    @staticmethod
    def _add_log(
        session: AsyncSession, user_id: UUID, outcome: str, attempt: SignInAttempt
    ) -> None:
        session.add(
            LoginEvent(
                id=new_id(), user_id=user_id, outcome=outcome, client_kind=attempt.kind.value,
                ip=attempt.client.ip, user_agent=attempt.client.user_agent,
            )
        )  # fmt: skip
