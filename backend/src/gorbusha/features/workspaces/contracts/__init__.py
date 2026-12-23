"""What other slices may use of workspaces (workspaces plan §3.2, ADR 0039, ADR 0053).

Every slice that lets people share its rows reads them through `AccessPolicy`: the policy
builds the predicate a slice puts into its own query, so the access check runs in the
query that reads the resource and is never cached (§7). Slices reach workspaces' services
through the port keys below and `CoreServices.ports`; they never import its internals.
Workspaces binds each port in the step that builds it; `SeatAllowance` is billing's to
bind, and until it is bound every join is refused (ADR 0053 point 7). The events
workspaces publishes are in `contracts.events`.
"""

from gorbusha.core.access.accounts import AccountKind, AccountStatus, Permission
from gorbusha.features.workspaces.contracts.access import (
    ACCESS_POLICY,
    ACCOUNT_ACCESS,
    AccessChange,
    AccessPolicy,
    Viewer,
)
from gorbusha.features.workspaces.contracts.accounts import (
    ACCOUNT_MODERATION,
    ACCOUNT_READER,
    PUBLIC_ACCOUNT_READER,
    REGISTRATION_ACCOUNTS,
    STORE_DIRECTORY_READER,
    AccountFacts,
    AccountMember,
    AccountMembership,
    AccountReader,
    PublicAccount,
    PublicAccountReader,
    StoreFacts,
    SupplierFacts,
    choose_account,
)
from gorbusha.features.workspaces.contracts.audit import AUDIT_LOG, AuditEntry, AuditLog
from gorbusha.features.workspaces.contracts.directory import PublicStore
from gorbusha.features.workspaces.contracts.knowledge import KNOWLEDGE_TRANSFER, TransferredFile
from gorbusha.features.workspaces.contracts.memberships import (
    ACCOUNT_TEAM_LIMIT,
    MEMBERSHIP_READER,
    SEAT_ALLOWANCE,
    WORKSPACE_READER,
    ActiveMembership,
    PaidSeats,
    SeatAllowance,
    WorkspaceFacts,
)
from gorbusha.features.workspaces.domain.access import AccessLevel, Grantee, GranteeKind
from gorbusha.features.workspaces.domain.audit import AuditAction
from gorbusha.features.workspaces.domain.roles import WorkspaceRole

__all__ = [
    "ACCESS_POLICY",
    "ACCOUNT_ACCESS",
    "ACCOUNT_MODERATION",
    "ACCOUNT_READER",
    "ACCOUNT_TEAM_LIMIT",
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
    "AccountFacts",
    "AccountKind",
    "AccountMember",
    "AccountMembership",
    "AccountReader",
    "AccountStatus",
    "ActiveMembership",
    "AuditAction",
    "AuditEntry",
    "AuditLog",
    "Grantee",
    "GranteeKind",
    "PaidSeats",
    "Permission",
    "PublicAccount",
    "PublicAccountReader",
    "PublicStore",
    "SeatAllowance",
    "StoreFacts",
    "SupplierFacts",
    "TransferredFile",
    "Viewer",
    "WorkspaceFacts",
    "WorkspaceRole",
    "choose_account",
]
