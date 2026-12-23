"""The platform's accounts: suppliers and stores, their people and the operator's sanctions."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.access.accounts import AccountKind, AccountStatus, JobTitle, Permission
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.keys import PortKey
from gorbusha.features.workspaces.contracts.directory import StoreDirectoryReader
from gorbusha.features.workspaces.domain.accounts import DirectoryStatus


@dataclass(frozen=True, slots=True)
class SupplierFacts:
    """The public profile of a supplier account."""

    description: str
    rating: Decimal
    min_order: int
    tags: tuple[str, ...]
    directory_status: DirectoryStatus
    telegram_username: str = ""


@dataclass(frozen=True, slots=True)
class StoreFacts:
    """The public profile of a store account."""

    profile: str
    telegram_username: str = ""


@dataclass(frozen=True, slots=True)
class AccountFacts:
    """A supplier or a store, as another slice sees it."""

    org_id: UUID
    kind: AccountKind
    status: AccountStatus
    name: str
    legal_name: str
    city: str
    address: str
    contact_name: str
    phone: str
    email: str
    since: date | None
    plan_id: UUID | None
    supplier: SupplierFacts | None
    store: StoreFacts | None
    created_at: datetime | None = None
    slug: str = ""
    avatar_key: str | None = None


@dataclass(frozen=True, slots=True)
class AccountMember:
    """One active person of an account, as a picker lists them."""

    user_id: UUID
    job_title: JobTitle
    is_owner: bool = False


@dataclass(frozen=True, slots=True)
class AccountMembership:
    """One account a person belongs to, with the job title and permissions there."""

    org_id: UUID
    membership_id: UUID
    kind: AccountKind
    status: AccountStatus
    job_title: JobTitle
    is_owner: bool
    permissions: frozenset[Permission]


@dataclass(frozen=True, slots=True)
class PublicAccount:
    """The public half of an account: what a counterpart may know before a conversation."""

    org_id: UUID
    kind: AccountKind
    status: AccountStatus
    name: str
    phone: str


ACCOUNT_PRIORITY: Final = (AccountKind.SUPPLIER, AccountKind.STORE)


def choose_account(
    memberships: Collection[AccountMembership],
    role_hint: str | None,
    permission: Permission | None = None,
) -> AccountMembership:
    """The panel's account: the requested kind or the primary one, active and permitted.

    A person may hold both a supplier and a store account. Without a hint the supplier is
    primary; a frozen account is refused as `account_blocked`, and a missing right as
    `forbidden`.
    """
    wanted = None
    if role_hint is not None:
        if role_hint not in {kind.value for kind in AccountKind}:
            raise AppError("portal_role_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        wanted = AccountKind(role_hint)
    allowed = [item for item in memberships if wanted is None or item.kind is wanted]
    if not allowed:
        raise AppError("account_not_found", HTTPStatus.NOT_FOUND)
    usable = [item for item in allowed if item.status is AccountStatus.ACTIVE]
    if not usable:
        raise AppError("account_blocked", HTTPStatus.FORBIDDEN)
    chosen = min(usable, key=lambda item: ACCOUNT_PRIORITY.index(item.kind))
    if permission is not None and permission not in chosen.permissions:
        raise AppError("forbidden", HTTPStatus.FORBIDDEN)
    return chosen


class AccountReader(Protocol):
    """Accounts and memberships for the portal, the account API and the operator."""

    async def memberships(
        self, session: AsyncSession, user_id: UUID
    ) -> tuple[AccountMembership, ...]:
        """The person's active memberships with their account kind and permissions."""
        ...

    async def account(self, session: AsyncSession, org_id: UUID) -> AccountFacts | None:
        """One account with its kind profile, or None when it does not exist."""
        ...

    async def members(self, session: AsyncSession, org_id: UUID) -> tuple[AccountMember, ...]:
        """The active people of the account, oldest membership first."""
        ...

    async def members_for_operator(
        self, session: AsyncSession, org_id: UUID
    ) -> tuple[AccountMember, ...]:
        """The account's active people for a moderation decision, across tenants."""
        ...

    async def all_accounts(self, session: AsyncSession) -> tuple[AccountFacts, ...]:
        """Every account of the database, for a platform-wide derived projection."""
        ...


class PublicAccountReader(Protocol):
    """An account by id across tenants, through the owner's SECURITY DEFINER function."""

    async def public_account(self, session: AsyncSession, org_id: UUID) -> PublicAccount | None:
        """The account's public fields, or None when it does not exist."""
        ...


class AccountModeration(Protocol):
    """The operator's sanctions on one account: pause, block and their reversal."""

    async def restrict(self, account_id: UUID, reason: str) -> None:
        """Pause an active account temporarily."""
        ...

    async def reinstate(self, account_id: UUID, reason: str) -> None:
        """Return a paused account to active."""
        ...

    async def block(self, account_id: UUID, reason: str) -> None:
        """Freeze an active account."""
        ...

    async def unblock(self, account_id: UUID, reason: str) -> None:
        """Return a blocked account to active."""
        ...


class RegistrationAccounts(Protocol):
    """Opens the pending account of a registration once its payment is made."""

    async def activate(self, user_id: UUID, account_id: UUID, plan_id: UUID) -> None:
        """Make the paid account active, point it at its plan and resume it."""
        ...


ACCOUNT_READER: Final = PortKey[AccountReader]("workspaces.account_reader")
PUBLIC_ACCOUNT_READER: Final = PortKey[PublicAccountReader]("workspaces.public_account_reader")
ACCOUNT_MODERATION: Final = PortKey[AccountModeration]("workspaces.account_moderation")
REGISTRATION_ACCOUNTS: Final = PortKey[RegistrationAccounts]("workspaces.registration_accounts")
STORE_DIRECTORY_READER: Final = PortKey[StoreDirectoryReader]("workspaces.store_directory_reader")
