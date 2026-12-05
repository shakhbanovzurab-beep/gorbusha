"""What other slices may use of workspaces (workspaces plan §3.2, ADR 0039, ADR 0053).

Every slice that lets people share its rows reads them through `AccessPolicy`: the policy
builds the predicate a slice puts into its own query, so the access check runs in the
query that reads the resource and is never cached (§7). Slices reach workspaces' services
through the port keys below and `CoreServices.ports`; they never import its internals.
Workspaces binds each port in the step that builds it; `SeatAllowance` is billing's to
bind, and until it is bound every join is refused (ADR 0053 point 7). The events
workspaces publishes are in `contracts.events`.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy import ColumnElement
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.access.shareable import ShareableResource
from gorbusha.core.events.domain_event import EventCode
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.keys import PortKey
from gorbusha.features.workspaces.domain.access import (
    AccessLevel,
    Audience,
    AudienceKind,
    Grantee,
    GranteeKind,
)
from gorbusha.features.workspaces.domain.accounts import (
    AccountKind,
    AccountStatus,
    DirectoryStatus,
    JobTitle,
    Permission,
)
from gorbusha.features.workspaces.domain.audit import AuditAction
from gorbusha.features.workspaces.domain.memberships import MembershipState, RemovalReason
from gorbusha.features.workspaces.domain.roles import WorkspaceRole

__all__ = [
    "ACCESS_POLICY",
    "ACCOUNT_ACCESS",
    "ACCOUNT_MODERATION",
    "ACCOUNT_READER",
    "AUDIT_LOG",
    "KNOWLEDGE_TRANSFER",
    "MEMBERSHIP_READER",
    "PUBLIC_ACCOUNT_READER",
    "REGISTRATION_ACCOUNTS",
    "SEAT_ALLOWANCE",
    "STORE_DIRECTORY_READER",
    "WORKSPACE_READER",
    "AccessChange",
    "AccessLevel",
    "AccessPolicy",
    "AccountBrief",
    "AccountFacts",
    "AccountKind",
    "AccountMember",
    "AccountMembership",
    "AccountModeration",
    "AccountReader",
    "AccountStatus",
    "ActiveMembership",
    "Audience",
    "AudienceKind",
    "AuditAction",
    "AuditEntry",
    "AuditLog",
    "CompanyDetails",
    "CreatedAccount",
    "Grantee",
    "GranteeKind",
    "KnowledgeTransfer",
    "MembershipReader",
    "MembershipState",
    "PaidSeats",
    "Permission",
    "PublicAccount",
    "PublicAccountReader",
    "PublicStore",
    "RegistrationAccounts",
    "RemovalReason",
    "SeatAllowance",
    "StoreDirectoryReader",
    "TransferredFile",
    "Viewer",
    "WorkspaceFacts",
    "WorkspaceReader",
    "WorkspaceRole",
    "choose_account",
]


@dataclass(frozen=True, slots=True)
class SupplierFacts:
    """The public profile of a supplier account."""

    specialization: str
    description: str
    rating: Decimal
    delivery_days: int
    min_order: int
    tags: tuple[str, ...]
    directory_status: DirectoryStatus


@dataclass(frozen=True, slots=True)
class StoreFacts:
    """The public profile of a store account."""

    profile: str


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
class CreatedAccount:
    """A pending account made from a registration: its id and public slug."""

    account_id: UUID
    slug: str


REGISTRATION_ACCOUNTS: PortKey[RegistrationAccounts] = PortKey("workspaces.registration_accounts")


class RegistrationAccounts(Protocol):
    """Creates the pending account of a confirmed registration and activates it after payment."""

    async def create(  # noqa: PLR0913, PLR0917 — the registration and the operator share it
        self,
        session: AsyncSession,
        user_id: UUID,
        account_id: UUID,
        kind: AccountKind,
        company: CompanyDetails,
        status: str = "pending",
    ) -> CreatedAccount:
        """Write the account, its owner membership and its kind profile in the caller's session."""
        ...

    async def provision(
        self,
        home: Home,
        account: CreatedAccount,
        user_id: UUID,
        name: str,
        kind: AccountKind,
    ) -> None:
        """Give the committed account its mailbox; a mail failure never undoes the account."""
        ...

    async def registered(self, inn: str) -> bool:
        """Whether an account of either home already holds this INN."""
        ...

    async def activate(self, home: Home, user_id: UUID, account_id: UUID, plan_id: UUID) -> None:
        """Make the paid account active, point it at its plan and resume it."""
        ...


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


class PublicAccountReader(Protocol):
    """An account by id across tenants, through the owner's SECURITY DEFINER function."""

    async def public_account(self, session: AsyncSession, org_id: UUID) -> PublicAccount | None:
        """The account's public fields, or None when it does not exist."""
        ...


@dataclass(frozen=True, slots=True)
class PublicStore:
    """One store's public fields, as the supplier directory lists them."""

    org_id: UUID
    status: AccountStatus
    name: str
    city: str
    phone: str
    profile: str
    registered_at: datetime | None


class StoreDirectoryReader(Protocol):
    """Every store of the home, through the owner's SECURITY DEFINER function."""

    async def public_stores(self, session: AsyncSession) -> tuple[PublicStore, ...]:
        """The public fields of every active store of the transaction's home."""
        ...


@dataclass(frozen=True, slots=True)
class AccountBrief:
    """An account as the profile and the admin projection show it.

    `detail` is the supplier's specialization or description, the store's profile, or the
    legal name — the one line the admin reads under the company.
    """

    account_id: UUID
    kind: AccountKind
    status: AccountStatus
    name: str
    legal_name: str
    city: str
    detail: str | None
    job_title: JobTitle
    is_owner: bool
    permissions: frozenset[Permission]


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

    async def accounts_of(
        self, session: AsyncSession, user_ids: Collection[UUID]
    ) -> Mapping[UUID, tuple[AccountBrief, ...]]:
        """The active memberships of these people with their account fields.

        The session's tenancy names the person whose rows row-level security admits; the
        admin reads one person at a time. The result keeps membership order (oldest first).
        """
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
        """Every account of the home, for a platform-wide derived projection."""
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


@dataclass(frozen=True, slots=True)
class Viewer:
    """The person reading, and the workspace a screen narrows its list to.

    `within` narrows a workspace screen to that workspace; it is not a boundary. Leo never
    sets it: the access policy alone bounds what a person reads (ADR 0053 point 8).
    `account_id` and `permissions` are the Gorbusha account the request acts in; the
    account policy reads them, the retained workspace policy ignores them.
    """

    user_id: UUID
    within: UUID | None = None
    account_id: UUID | None = None
    permissions: frozenset[Permission] = frozenset()


@dataclass(frozen=True, slots=True)
class AccessChange:
    """A new access level and grants for one row of a workspace, by whoever asks for it.

    The policy checks that the actor may manage the row; the platform's admin (`None`)
    may change any row of the workspace.
    """

    resource: ShareableResource
    resource_id: UUID
    org_id: UUID
    level: AccessLevel
    grantees: frozenset[Grantee]
    actor: Viewer | None


class AccessPolicy(Protocol):
    """The one access policy every read and write of a shareable resource goes through (§7)."""

    def readable(self, resource: ShareableResource, viewer: Viewer) -> ColumnElement[bool]:
        """The predicate that admits exactly the rows the viewer may read."""
        ...

    def manageable(self, resource: ShareableResource, viewer: Viewer) -> ColumnElement[bool]:
        """The predicate that admits exactly the rows whose access the viewer may change."""
        ...

    async def filter_readable(
        self,
        session: AsyncSession,
        resource: ShareableResource,
        ids: Collection[UUID],
        viewer: Viewer,
    ) -> frozenset[UUID]:
        """The ids the viewer may read now, in one query: search hits re-checked (§7)."""
        ...

    async def shared_into(
        self,
        session: AsyncSession,
        resource: ShareableResource,
        ids: Collection[UUID],
        viewer: Viewer,
    ) -> Mapping[UUID, UUID]:
        """For someone else's personal rows among `ids` that reach the viewer through a share,
        a workspace each is shared into that admits the viewer: the space Leo names such a
        source by (ADR 0068 AG-D1). The viewer's own rows and workspace rows are absent."""
        ...

    async def set_access(self, session: AsyncSession, change: AccessChange) -> None:
        """Write the level, the grants, the audit row and the event in the caller's transaction.

        The transaction's scope names the workspace. A row the actor may not manage is
        answered as missing; a grantee from outside the workspace is refused.
        """
        ...


@dataclass(frozen=True, slots=True)
class ActiveMembership:
    """One workspace a person belongs to, with their role there."""

    org_id: UUID
    membership_id: UUID
    role: WorkspaceRole


class MembershipReader(Protocol):
    """A person's memberships, read in the caller's transaction and never cached (§7)."""

    async def active(self, session: AsyncSession, user_id: UUID) -> tuple[ActiveMembership, ...]:
        """The person's active memberships in the home of the transaction."""
        ...

    async def has_memberships(self, session: AsyncSession, user_id: UUID) -> bool:
        """Whether the person holds an active or hidden membership (the transfer guard)."""
        ...

    async def members(
        self, session: AsyncSession, org_id: UUID, user_ids: Collection[UUID]
    ) -> Mapping[UUID, ActiveMembership]:
        """The active members of an active workspace among `user_ids`, by person.

        Tasks checks an assignee and names its people through it (tasks plan step 3a).
        """
        ...


@dataclass(frozen=True, slots=True)
class WorkspaceFacts:
    """A workspace as other slices name it: its id, its address in the cabinet and its name."""

    org_id: UUID
    slug: str
    name: str


class WorkspaceReader(Protocol):
    """Workspaces and their projects, read in the caller's transaction (tasks plan step 3a)."""

    async def workspaces(
        self, session: AsyncSession, org_ids: Collection[UUID]
    ) -> Mapping[UUID, WorkspaceFacts]:
        """The workspaces among `org_ids` the transaction's person may read."""
        ...

    async def projects(
        self, session: AsyncSession, org_id: UUID, project_ids: Collection[UUID]
    ) -> frozenset[UUID]:
        """The projects of the workspace among `project_ids`."""
        ...


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """One administrative action or access change; codes and ids only, no names or text."""

    org_id: UUID
    action: AuditAction
    # None — администратор платформы.
    actor_membership_id: UUID | None
    target_kind: EventCode
    target_id: UUID | None = None
    # Коды и числа: роль, ключи настроек, «10 → 12»; имена и адреса читаются при показе.
    value: EventCode | None = None


class AuditLog(Protocol):
    """Appends to the workspace audit log in the caller's transaction (inv-17)."""

    async def record(self, session: AsyncSession, entry: AuditEntry) -> None:
        """Append one row; the application role can never change or delete it."""
        ...


@dataclass(frozen=True, slots=True)
class TransferredFile:
    """A file handed over to a workspace: its knowledge item there and the level it keeps.

    The item's grants now stand under the file, so the owner of the file writes `level`
    into the file's row and the same people of the workspace keep reading it.
    """

    item_id: UUID
    level: AccessLevel


class KnowledgeTransfer(Protocol):
    """Hands a member's shared file over to the workspace, for files' transfer route."""

    async def transfer(
        self, session: AsyncSession, org_id: UUID, file_id: UUID, actor_id: UUID
    ) -> TransferredFile:
        """Make the actor's personal item of the file the workspace's upload, in this transaction.

        The transaction's scope names the receiving workspace. The file's items in every
        other workspace are withdrawn and one `file_transferred` audit row is written. A
        missing workspace or a non-member answers 404, a suspended workspace 423, a file the
        actor has not shared there 409 `share_first`; a repeat answers the same item.
        """
        ...


# Сколько человек держит один аккаунт: владелец и продажники (решение владельца, 2026-11-25).
ACCOUNT_TEAM_LIMIT: Final = 5


@dataclass(frozen=True, slots=True)
class PaidSeats:
    """The seats billing sells a workspace, and the end of its trial."""

    paid: int
    trial_ends_at: datetime | None


class SeatAllowance(Protocol):
    """Billing's seats of a workspace (fr-15); bound by billing, required for every join."""

    async def seats(self, session: AsyncSession, org_id: UUID) -> PaidSeats:
        """The seats paid for now, read under the workspace's row lock by the caller.

        The daily inv-16 check calls it in a sweep transaction too, so billing grants the
        sweep role `SELECT` on what it reads here.
        """
        ...

    async def start_trial(self, session: AsyncSession, org_id: UUID, seats: int) -> PaidSeats:
        """Start the trial of a new workspace with this many seats."""
        ...


ACCESS_POLICY: Final = PortKey[AccessPolicy]("workspaces.access_policy")
ACCOUNT_ACCESS: Final = PortKey[AccessPolicy]("workspaces.account_access")
ACCOUNT_READER: Final = PortKey[AccountReader]("workspaces.account_reader")
ACCOUNT_MODERATION: Final = PortKey[AccountModeration]("workspaces.account_moderation")
PUBLIC_ACCOUNT_READER: Final = PortKey[PublicAccountReader]("workspaces.public_account_reader")
STORE_DIRECTORY_READER: Final = PortKey[StoreDirectoryReader]("workspaces.store_directory_reader")
MEMBERSHIP_READER: Final = PortKey[MembershipReader]("workspaces.membership_reader")
AUDIT_LOG: Final = PortKey[AuditLog]("workspaces.audit_log")
SEAT_ALLOWANCE: Final = PortKey[SeatAllowance]("workspaces.seat_allowance")
KNOWLEDGE_TRANSFER: Final = PortKey[KnowledgeTransfer]("workspaces.knowledge_transfer")
WORKSPACE_READER: Final = PortKey[WorkspaceReader]("workspaces.workspace_reader")
