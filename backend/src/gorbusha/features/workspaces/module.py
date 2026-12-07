"""The workspaces slice as composition sees it (workspaces plan §3.1).

Built in every role: the API binds the ports other slices call, the workers run the
account window's task, its consumers (identity's window, files' deletions) and the
invariant checks the scheduler queues. The routes join in the later steps of the plan.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.workspaces.application.account_avatars import AccountAvatars
from gorbusha.features.workspaces.application.account_data import OWNER, WorkspacesAccountData
from gorbusha.features.workspaces.application.account_policy import AccountAccessPolicy
from gorbusha.features.workspaces.application.admin_accounts import AdminAccounts
from gorbusha.features.workspaces.application.invariant_checks import PolicySelfTest, SeatCheck
from gorbusha.features.workspaces.application.invitations import (
    Invitations,
    InvitationWiring,
)
from gorbusha.features.workspaces.application.knowledge_transfer import WorkspaceKnowledgeTransfer
from gorbusha.features.workspaces.application.lifecycle import Lifecycle
from gorbusha.features.workspaces.application.members import Members
from gorbusha.features.workspaces.application.portal import Portal
from gorbusha.features.workspaces.application.registration_accounts import (
    RegistrationAccountsService,
)
from gorbusha.features.workspaces.application.store_directory import StoreDirectory
from gorbusha.features.workspaces.application.team import Team as TeamService
from gorbusha.features.workspaces.channels.agent_stores import STORES_TOOLS, stores_tools
from gorbusha.features.workspaces.channels.consumers import AccountWindow
from gorbusha.features.workspaces.channels.file_consumers import DeletedFiles
from gorbusha.features.workspaces.channels.http.accounts import build_accounts_router
from gorbusha.features.workspaces.channels.http.admin_accounts import build_admin_accounts_router
from gorbusha.features.workspaces.channels.http.invitations import build_invitations_router
from gorbusha.features.workspaces.channels.tasks import PERIODIC_JOBS, task_handlers
from gorbusha.features.workspaces.contracts import (
    ACCESS_POLICY,
    ACCOUNT_ACCESS,
    ACCOUNT_MODERATION,
    ACCOUNT_READER,
    AUDIT_LOG,
    KNOWLEDGE_TRANSFER,
    MEMBERSHIP_READER,
    PUBLIC_ACCOUNT_READER,
    REGISTRATION_ACCOUNTS,
    STORE_DIRECTORY_READER,
    WORKSPACE_READER,
)
from gorbusha.features.workspaces.contracts.batches import (
    ACCOUNT_AVATAR_URLS,
    ACCOUNT_AVATARS,
    PUBLIC_ACCOUNTS,
)
from gorbusha.features.workspaces.contracts.events import (
    AccessChanged,
    KnowledgeItemAdded,
    KnowledgeItemRemoved,
    MeetingShared,
    MeetingUnshared,
    MemberJoined,
    MemberRemoved,
    MemberRoleChanged,
    ProjectDeleted,
    TeamDeleted,
    WorkspaceCreated,
    WorkspaceDeleted,
    WorkspaceDeletionCancelled,
    WorkspaceDeletionScheduled,
    WorkspaceResumed,
    WorkspaceSuspended,
)
from gorbusha.features.workspaces.emails.invitation import INVITATION_MAIL
from gorbusha.features.workspaces.infrastructure.access_records import (
    Invitation,
    ResourceGrant,
    WorkspaceKnowledgeItem,
    WorkspaceMeetingShare,
)
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from gorbusha.features.workspaces.infrastructure.audit_records import DirectoryDomain, OrgAuditEvent
from gorbusha.features.workspaces.infrastructure.membership_reader import (
    MembershipDirectory,
    WorkspaceDirectory,
)
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
    Project,
    StoreProfile,
    SupplierProfile,
    Team,
    TeamMember,
)
from gorbusha.features.workspaces.objectives import WORKSPACES_MONITORS

# Членства человека: стираются как удаление из пространства, строка остаётся без должности.
ACCOUNT_DATA = AccountDataSpec(OWNER, (TableCoverage("memberships", Treatment.ERASE),))


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Bind the ports and the registry's handler; register the account window's task."""
    audit = WorkspaceAuditLog()
    account_data = WorkspacesAccountData(services.transactions, services.outbox, audit)
    policy = AccountAccessPolicy()
    members = Members(services.transactions, services.outbox, audit)
    team = TeamService(services.transactions, services.ports, members)
    invitations = Invitations(
        InvitationWiring(
            transactions=services.transactions,
            team=team,
            ports=services.ports,
            outbox=services.outbox,
            audit=audit,
            email=services.email,
            base_url=str(services.settings.email.public_base_url),
        )
    )
    admin_accounts = AdminAccounts(services.transactions, audit)
    avatars = AccountAvatars(services.transactions, services.objects)
    directories = StoreDirectory(services.transactions, services.ports)
    lifecycle = Lifecycle(services.transactions, services.outbox, audit, services.ports)
    checks = (
        PolicySelfTest(services.transactions, policy, services.shareable, services.registry),
        SeatCheck(services.transactions, services.ports, services.registry),
    )
    yield FeatureParts(
        http_routers=(
            build_accounts_router(
                Portal(services.transactions, services.ports),
                team,
                lifecycle,
                directories,
                services.ports,
            ),
            build_invitations_router(invitations, services.ports),
            build_admin_accounts_router(admin_accounts, services.ports),
        ),
        email_templates=(INVITATION_MAIL,),
        agent_tools=stores_tools(services.transactions, services.ports),
        task_handlers=task_handlers(services.transactions, checks),
        periodic_jobs=PERIODIC_JOBS,
        subscriptions=(
            *AccountWindow(services.tasks).subscriptions(),
            *DeletedFiles(services.outbox).subscriptions(),
        ),
        provides=(
            ACCESS_POLICY.bind(policy),
            ACCOUNT_ACCESS.bind(policy),
            ACCOUNT_READER.bind(AccountDirectory()),
            ACCOUNT_AVATARS.bind(avatars),
            ACCOUNT_AVATAR_URLS.bind(avatars),
            ACCOUNT_MODERATION.bind(admin_accounts),
            PUBLIC_ACCOUNT_READER.bind(AccountDirectory()),
            PUBLIC_ACCOUNTS.bind(AccountDirectory()),
            STORE_DIRECTORY_READER.bind(AccountDirectory()),
            MEMBERSHIP_READER.bind(MembershipDirectory()),
            WORKSPACE_READER.bind(WorkspaceDirectory()),
            AUDIT_LOG.bind(audit),
            KNOWLEDGE_TRANSFER.bind(WorkspaceKnowledgeTransfer(services.outbox, audit)),
            ACCOUNT_DATA_HANDLERS.bind(account_data),
            REGISTRATION_ACCOUNTS.bind(
                RegistrationAccountsService(
                    services.transactions, services.outbox, audit, services.ports
                )
            ),
        ),
    )


WORKSPACES = FeatureModule(
    name="workspaces",
    build=build,
    account_data=(ACCOUNT_DATA,),
    agent_tools=STORES_TOOLS,
    monitors=WORKSPACES_MONITORS,
    models=(
        Organization,
        Membership,
        SupplierProfile,
        StoreProfile,
        Team,
        TeamMember,
        Project,
        Invitation,
        ResourceGrant,
        WorkspaceMeetingShare,
        WorkspaceKnowledgeItem,
        OrgAuditEvent,
        DirectoryDomain,
    ),
    events=(
        WorkspaceCreated,
        WorkspaceSuspended,
        WorkspaceResumed,
        WorkspaceDeletionScheduled,
        WorkspaceDeletionCancelled,
        WorkspaceDeleted,
        MemberJoined,
        MemberRemoved,
        MemberRoleChanged,
        TeamDeleted,
        ProjectDeleted,
        AccessChanged,
        MeetingShared,
        MeetingUnshared,
        KnowledgeItemAdded,
        KnowledgeItemRemoved,
    ),
)
