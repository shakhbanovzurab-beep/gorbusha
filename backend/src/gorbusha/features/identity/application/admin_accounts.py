"""Accounts the admin opens: a supplier or a store with an email login and a password (ADR 0095).

Nobody registers on their own: the admin opens every account and hands its password over. A
supplier opens active. A store opens active, or awaiting its registration payment, which it
makes in the cabinet before the account works (billing step 8). The address is claimed in
the directory first and released if the account cannot be written. The account's mailbox on
the platform's domain gets the name the admin chose, checked before anything is written, and
is made and connected right after the account.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

import structlog

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.application import form_errors as errors
from gorbusha.features.identity.contracts import AccountRegistered, OperatorActed, OperatorAction
from gorbusha.features.identity.domain.consents import CONSENT_VERSION, ConsentKind
from gorbusha.features.identity.domain.directory import email_hmac
from gorbusha.features.identity.domain.emails import InvalidEmailError, normalize_email
from gorbusha.features.identity.domain.passwords import new_password_problem
from gorbusha.features.identity.infrastructure.directory import ClaimOutcome, Directory
from gorbusha.features.identity.infrastructure.password_hasher import PasswordHasher
from gorbusha.features.identity.infrastructure.records import User, UserConsent
from gorbusha.features.mail.contracts import MAILBOX_PROVISIONER, MailboxOutcome
from gorbusha.features.workspaces.contracts import (
    REGISTRATION_ACCOUNTS,
    AccountKind,
    CompanyDetails,
    CreatedAccount,
)

log = structlog.stdlib.get_logger(__name__)

# Согласия, которые журнал пишет человеку при открытии аккаунта администратором.
OPENING_CONSENTS: tuple[tuple[ConsentKind, bool], ...] = (
    (ConsentKind.PERSONAL_DATA, True),
    (ConsentKind.CROSS_BORDER, True),
    (ConsentKind.MARKETING, False),
)


@dataclass(frozen=True, slots=True)
class AccountOpening:
    """The admin's form: who signs in, with what password, and the company they work for."""

    kind: AccountKind
    email: str
    password: str
    full_name: str
    company_name: str
    # Магазин платит регистрационный взнос в кабинете, прежде чем аккаунт заработает.
    awaiting_payment: bool = False
    # Имя ящика до «@» на домене платформы; None — имя выводится из названия аккаунта.
    mailbox: str | None = None


@dataclass(frozen=True, slots=True)
class OpenedAccount:
    """The person who signs in and the account they own."""

    user_id: UUID
    account: CreatedAccount
    # Ящик аккаунта: адрес, ready или failed и код причины; None — на платформе нет почты.
    mailbox: MailboxOutcome | None


class AdminAccounts:
    """Opens a verified account on the admin's behalf; no email is sent."""

    def __init__(  # noqa: PLR0913, PLR0917 — the service's dependencies
        self,
        transactions: Transactions,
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

    async def open(self, opening: AccountOpening) -> OpenedAccount:
        """Write the person and the account, then its mailbox."""
        if opening.awaiting_payment and opening.kind is not AccountKind.STORE:
            raise errors.invalid("payment_for_stores_only")
        problem = new_password_problem(opening.password)
        if problem is not None:
            raise errors.invalid(problem.value)
        try:
            address = normalize_email(opening.email)
        except InvalidEmailError as error:
            raise errors.invalid("email_invalid") from error
        if opening.mailbox is not None:
            await self._vet_mailbox(opening.mailbox)
        user_id, account_id = new_id(), new_id()
        address_hmac = email_hmac(self._directory_key, address)
        if await self._directory.claim(address_hmac, user_id) is ClaimOutcome.TAKEN:
            raise AppError("email_registered", HTTPStatus.CONFLICT)
        try:
            created = await self._write(user_id, account_id, address.value, opening)
        except Exception:
            await self._directory.release(address_hmac, user_id)
            raise
        await self._directory.activate(address_hmac, user_id)
        mailbox = await self._ports.get(REGISTRATION_ACCOUNTS).provision(
            created, user_id, opening.company_name, opening.kind, opening.mailbox
        )
        log.info(
            "Администратор открыл аккаунт",
            account_id=str(created.account_id),
            kind=opening.kind.value,
            awaiting_payment=opening.awaiting_payment,
            mailbox_status=mailbox.status if mailbox else None,
            mailbox_error=mailbox.error if mailbox else None,
        )
        return OpenedAccount(user_id, created, mailbox)

    async def _vet_mailbox(self, name: str) -> None:
        """Refuse the form before anything is written when the chosen mailbox cannot be made."""
        provisioners = self._ports.all(MAILBOX_PROVISIONER)
        if not provisioners:
            raise AppError("mailbox_provider_unavailable", HTTPStatus.SERVICE_UNAVAILABLE)
        problem = await provisioners[0].vet(name)
        if problem in {"mailbox_invalid", "mailbox_reserved"}:
            raise errors.invalid(problem)
        if problem == "mailbox_taken":
            raise AppError(problem, HTTPStatus.CONFLICT)
        if problem is not None:
            log.warning("Почтовый провайдер не ответил на проверку имени", problem=problem)
            raise AppError("mailbox_provider_unavailable", HTTPStatus.SERVICE_UNAVAILABLE)

    async def _write(
        self, user_id: UUID, account_id: UUID, email: str, opening: AccountOpening
    ) -> CreatedAccount:
        now = datetime.now(UTC)
        password_hash = await self._hasher.hash(opening.password)
        async with self._transactions.begin(TenancyScope(user_id, account_id)) as session:
            session.add(
                User(
                    id=user_id,
                    email=email,
                    password_hash=password_hash,
                    full_name=opening.full_name,
                    country=None,
                    language="ru",
                    email_verified_at=now,
                )
            )
            for kind, granted in OPENING_CONSENTS:
                session.add(
                    UserConsent(
                        id=new_id(),
                        user_id=user_id,
                        kind=kind.value,
                        granted=granted,
                        version=CONSENT_VERSION,
                        source="migration",
                        recorded_at=now,
                    )
                )
            await self._outbox.add(session, AccountRegistered(user_id=user_id))
            await self._outbox.add(
                session,
                OperatorActed(
                    target_user_id=user_id,
                    action=OperatorAction.ACCOUNT_OPENED,
                    reason_code=opening.kind.value,
                ),
            )
            company = CompanyDetails(
                name=opening.company_name, legal_name="", inn="", kpp="", ogrn="", address="",
                city="", phone="", email=email, contact_name=opening.full_name,
            )  # fmt: skip
            status = "pending" if opening.awaiting_payment else "active"
            return await self._ports.get(REGISTRATION_ACCOUNTS).create(
                session, user_id, account_id, opening.kind, company, status=status
            )
