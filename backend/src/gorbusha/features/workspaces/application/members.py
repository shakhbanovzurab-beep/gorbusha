"""Members of a workspace: their role, removal and leaving (§7, §3.6).

Every action runs in one transaction of the workspace's scope, reads the actor's role in
it, decides with the domain's rules and leaves one audit row.
"""

from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.application.acting import (
    acting_member,
    org_and_user,
    refuse_unless,
)
from gorbusha.features.workspaces.application.departures import Ending, end_membership
from gorbusha.features.workspaces.application.positions import Positions
from gorbusha.features.workspaces.contracts import AuditAction, AuditEntry, AuditLog
from gorbusha.features.workspaces.contracts.events import MemberRoleChanged
from gorbusha.features.workspaces.domain.accounts import job_title_of
from gorbusha.features.workspaces.domain.memberships import STANDING, MembershipState, RemovalReason
from gorbusha.features.workspaces.domain.roles import (
    WorkspaceAction,
    WorkspaceRole,
    may,
    may_manage_member,
    may_set_role,
)
from gorbusha.features.workspaces.infrastructure.organization_records import Membership


class Members:
    """Roles, removals and departures of members; `positions` holds the job titles."""

    def __init__(self, transactions: Transactions, outbox: EventOutbox, audit: AuditLog) -> None:
        self._transactions = transactions
        self._outbox = outbox
        self._audit = audit
        self.positions = Positions(transactions, outbox, audit)

    async def change_role(self, scope: TenancyScope, target_id: UUID, role: WorkspaceRole) -> None:
        """Give a member a new role; ownership moves only by transfer."""
        org_id, user_id = org_and_user(scope)
        async with self._transactions.begin(scope) as session:
            acting = await acting_member(session, org_id, user_id, lock=True)
            target_role = await _member_role(session, org_id, target_id)
            refuse_unless(allowed=may_set_role(acting.actor, target_id, target_role, role))
            await session.execute(
                update(Membership)
                .where(Membership.id == target_id)
                .values(role=role, job_title=job_title_of(role).value)
            )
            entry = AuditEntry(
                org_id,
                AuditAction.ROLE_CHANGED,
                acting.actor.membership_id,
                "membership",
                target_id,
                role,
            )
            await self._audit.record(session, entry)
            await self._outbox.add(
                session, MemberRoleChanged(org_id=org_id, membership_id=target_id, role=role)
            )

    async def remove(self, scope: TenancyScope, target_id: UUID) -> None:
        """An admin removes a member; never the owner, never themselves."""
        org_id, user_id = org_and_user(scope)
        async with self._transactions.begin(scope) as session:
            acting = await acting_member(session, org_id, user_id, lock=True)
            target = (
                await session.execute(
                    select(Membership.user_id, Membership.role).where(
                        Membership.id == target_id,
                        Membership.org_id == org_id,
                        Membership.state.in_([state.value for state in STANDING]),
                    )
                )
            ).first()
            if target is None:
                raise AppError("member_not_found", HTTPStatus.NOT_FOUND)
            refuse_unless(
                allowed=may_manage_member(acting.actor, target_id, WorkspaceRole(target[1]))
            )
            ending = Ending(
                org_id,
                target_id,
                target[0],
                RemovalReason.REMOVED_BY_ADMIN,
                acting.actor.membership_id,
            )
            await end_membership(session, ending, self._outbox, self._audit)

    async def leave(self, scope: TenancyScope) -> None:
        """The person leaves the workspace; the owner hands ownership over first."""
        org_id, user_id = org_and_user(scope)
        async with self._transactions.begin(scope) as session:
            acting = await acting_member(session, org_id, user_id, lock=True)
            if not may(
                acting.actor, WorkspaceAction.LEAVE, members_can_invite=acting.members_can_invite
            ):
                raise AppError("owner_cannot_leave", HTTPStatus.CONFLICT)
            membership_id = acting.actor.membership_id
            ending = Ending(org_id, membership_id, user_id, RemovalReason.LEFT, membership_id)
            await end_membership(session, ending, self._outbox, self._audit)


async def _member_role(session: AsyncSession, org_id: UUID, membership_id: UUID) -> WorkspaceRole:
    role = await session.scalar(
        select(Membership.role).where(
            Membership.id == membership_id,
            Membership.org_id == org_id,
            Membership.state == MembershipState.ACTIVE,
        )
    )
    if role is None:
        raise AppError("member_not_found", HTTPStatus.NOT_FOUND)
    return WorkspaceRole(role)
