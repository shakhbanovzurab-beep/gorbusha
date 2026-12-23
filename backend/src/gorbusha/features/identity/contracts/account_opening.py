"""Opening an account together with its owner, for the admin's form (ADR 0095, ADR 0119).

Identity writes the person and asks for the account through `ACCOUNT_OPENER`; workspaces
writes the organization, the owner's membership and the kind's profile in the same
transaction, then has the account's mailbox made.
"""

from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.access.accounts import AccountKind, AccountStatus
from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class CompanyDetails:
    """The legal entity a registration creates: its names and registry numbers."""

    name: str
    legal_name: str
    inn: str
    kpp: str
    ogrn: str
    address: str
    city: str
    phone: str
    email: str
    contact_name: str


@dataclass(frozen=True, slots=True)
class AccountDraft:
    """The account to write: its owner, its side of the market, its company and its state."""

    account_id: UUID
    owner_id: UUID
    kind: AccountKind
    company: CompanyDetails
    # `pending` — аккаунт ждёт регистрационный платёж; `active` — работает сразу.
    status: AccountStatus = AccountStatus.PENDING


@dataclass(frozen=True, slots=True)
class CreatedAccount:
    """An account as it was written: its id and public slug."""

    account_id: UUID
    slug: str


@dataclass(frozen=True, slots=True)
class MailboxOutcome:
    """What became of the account's mailbox: its address, `ready` or `failed`, and why."""

    address: str | None
    status: str
    error: str | None


class AccountOpener(Protocol):
    """Writes the account of a new person and makes its mailbox."""

    async def vet_mailbox(self, name: str) -> str | None:
        """Why a chosen mailbox name cannot be made (a code), or None when it can."""
        ...

    async def create(self, session: AsyncSession, draft: AccountDraft) -> CreatedAccount:
        """Write the account, its owner membership and its kind profile in the caller's session."""
        ...

    async def provision(
        self, account: CreatedAccount, draft: AccountDraft, mailbox: str | None = None
    ) -> MailboxOutcome | None:
        """Give the committed account its mailbox (the admin's name, or one from the slug);
        a mail failure never undoes the account. None when the platform has no mail."""
        ...


ACCOUNT_OPENER: Final = PortKey[AccountOpener]("identity.account_opener")
