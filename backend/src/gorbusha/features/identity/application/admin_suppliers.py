"""An operator-created supplier account with an email login and a password (ADR 0085)."""

from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

import structlog

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import AccountRegistered
from gorbusha.features.identity.domain.directory import email_hmac
from gorbusha.features.identity.domain.emails import InvalidEmailError, normalize_email
from gorbusha.features.identity.domain.registration import CONSENT_VERSION
from gorbusha.features.identity.infrastructure.directory import ClaimOutcome, Directory
from gorbusha.features.identity.infrastructure.password_hasher import PasswordHasher
from gorbusha.features.identity.infrastructure.records import User, UserConsent
from gorbusha.features.workspaces.contracts import (
    REGISTRATION_ACCOUNTS,
    AccountKind,
    CompanyDetails,
    CreatedAccount,
)

log = structlog.stdlib.get_logger(__name__)


class AdminSuppliers:
    """Creates a verified supplier account on the operator's behalf; no email code is sent."""

    def __init__(  # noqa: PLR0913, PLR0917 — the service's dependencies
        self,
        transactions: HomeTransactions,
        directory: Directory,
        hasher: PasswordHasher,
        directory_key: bytes,
        outbox: EventOutbox,
        ports: PortDirectory,
    ) -> None:
        self._transactions = transactions
        self._directory = directory
        self._hasher = hasher
        self._directory_key = directory_key
        self._outbox = outbox
        self._ports = ports

    async def create(
        self,
        home: Home,
        email: str,
        password: str,
        full_name: str,
        company_name: str,
    ) -> CreatedAccount:
        """Write the person and the active supplier account, then its mailbox."""
        try:
            address = normalize_email(email)
        except InvalidEmailError as error:
            raise AppError("email_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        user_id, account_id = new_id(), new_id()
        address_hmac = email_hmac(self._directory_key, address)
        outcome = await self._directory.claim(address_hmac, user_id, home)
        if outcome is ClaimOutcome.TAKEN:
            raise AppError("email_registered", HTTPStatus.CONFLICT)
        try:
            created = await self._write(
                home, user_id, account_id, address.value, password, full_name, company_name
            )
        except Exception:
            await self._directory.release(address_hmac, user_id)
            raise
        await self._directory.activate(address_hmac, user_id)
        await self._ports.get(REGISTRATION_ACCOUNTS).provision(
            home, created, user_id, company_name, AccountKind.SUPPLIER
        )
        log.info("Оператор создал поставщика", account_id=str(created.account_id))
        return created

    async def _write(  # noqa: PLR0913, PLR0917 — one operator form
        self,
        home: Home,
        user_id: UUID,
        account_id: UUID,
        email: str,
        password: str,
        full_name: str,
        company_name: str,
    ) -> CreatedAccount:
        now = datetime.now(UTC)
        password_hash = await self._hasher.hash(password)
        async with self._transactions.begin(TenancyScope(home, user_id, account_id)) as session:
            session.add(
                User(
                    id=user_id,
                    email=email,
                    password_hash=password_hash,
                    full_name=full_name,
                    country="RU" if home is Home.RU else None,
                    language="ru",
                    email_verified_at=now,
                )
            )
            for kind, granted in (
                ("personal_data", True),
                ("cross_border", True),
                ("marketing", False),
            ):
                session.add(
                    UserConsent(
                        id=new_id(),
                        user_id=user_id,
                        kind=kind,
                        granted=granted,
                        version=CONSENT_VERSION,
                        source="migration",
                        recorded_at=now,
                    )
                )
            await self._outbox.add(session, AccountRegistered(user_id=user_id))
            company = CompanyDetails(
                name=company_name,
                legal_name="",
                inn="",
                kpp="",
                ogrn="",
                address="",
                city="",
                phone="",
                email=email,
                contact_name=full_name,
            )
            return await self._ports.get(REGISTRATION_ACCOUNTS).create(
                session, user_id, account_id, AccountKind.SUPPLIER, company, status="active"
            )
