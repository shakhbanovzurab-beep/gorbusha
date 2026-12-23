"""Positions in an account: a member's job title and rights, and who owns the account (§7)."""

from collections.abc import Collection
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select, update

from gorbusha.core.access.accounts import JobTitle, Permission
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.application.acting import org_and_user
from gorbusha.features.workspaces.contracts import AuditAction, AuditEntry, AuditLog
from gorbusha.features.workspaces.contracts.events import MemberRoleChanged
from gorbusha.features.workspaces.domain.memberships import MembershipState
from gorbusha.features.workspaces.domain.roles import WorkspaceRole
from gorbusha.features.workspaces.infrastructure.organization_records import Membership


class Positions:
    """What the head and the owner decide about the account's people."""

    def __init__(self, transactions: Transactions, outbox: EventOutbox, audit: AuditLog) -> None:
        self._transactions = transactions
        self._outbox = outbox
        self._audit = audit

    async def change_job_title(
        self,
        scope: TenancyScope,
        target_id: UUID,
        job_title: JobTitle,
        permissions: Collection[Permission] | None = None,
    ) -> None:
        """The head changes a member's job title and rights; the owner keeps their position."""
        org_id, user_id = org_and_user(scope)
        async with self._transactions.begin(scope) as session:
            actor = (
                await session.execute(
                    select(Membership.id, Membership.job_title).where(
                        Membership.org_id == org_id,
                        Membership.user_id == user_id,
                        Membership.state == MembershipState.ACTIVE,
                    )
                )
            ).first()
            if actor is None or actor[1] != JobTitle.HEAD.value:
                raise AppError("forbidden", HTTPStatus.FORBIDDEN)
            target = (
                await session.execute(
                    select(Membership.user_id, Membership.is_owner).where(
                        Membership.id == target_id,
                        Membership.org_id == org_id,
                        Membership.state == MembershipState.ACTIVE,
                    )
                )
            ).first()
            if target is None:
                raise AppError("member_not_found", HTTPStatus.NOT_FOUND)
            target_user, target_owner = target
            if target_user == user_id:
                raise AppError("own_position_locked", HTTPStatus.CONFLICT)
            if target_owner:
                raise AppError("owner_position_locked", HTTPStatus.CONFLICT)
            role = WorkspaceRole.ADMIN if job_title is JobTitle.HEAD else WorkspaceRole.MEMBER
            await session.execute(
                update(Membership)
                .where(Membership.id == target_id)
                .values(
                    job_title=job_title.value,
                    role=role,
                    permissions=(
                        None
                        if permissions is None
                        else sorted(permission.value for permission in permissions)
                    ),
                )
            )
            entry = AuditEntry(
                org_id,
                AuditAction.ROLE_CHANGED,
                actor[0],
                "membership",
                target_id,
                job_title.value,
            )
            await self._audit.record(session, entry)
            await self._outbox.add(
                session, MemberRoleChanged(org_id=org_id, membership_id=target_id, role=role)
            )

    async def transfer_ownership(self, scope: TenancyScope, target_id: UUID) -> None:
        """The owner hands the account to an active member; the previous owner becomes head
        admin."""
        org_id, user_id = org_and_user(scope)
        async with self._transactions.begin(scope) as session:
            actor = (
                await session.execute(
                    select(Membership.id, Membership.is_owner).where(
                        Membership.org_id == org_id,
                        Membership.user_id == user_id,
                        Membership.state == MembershipState.ACTIVE,
                    )
                )
            ).first()
            if actor is None or not actor[1]:
                raise AppError("forbidden", HTTPStatus.FORBIDDEN)
            target = (
                await session.execute(
                    select(Membership.user_id, Membership.is_owner).where(
                        Membership.id == target_id,
                        Membership.org_id == org_id,
                        Membership.state == MembershipState.ACTIVE,
                    )
                )
            ).first()
            if target is None:
                raise AppError("member_not_found", HTTPStatus.NOT_FOUND)
            if target[0] == user_id:
                raise AppError("already_owner", HTTPStatus.CONFLICT)
            if target[1]:
                raise AppError("already_owner", HTTPStatus.CONFLICT)
            await session.execute(
                update(Membership)
                .where(Membership.id == target_id)
                .values(role=WorkspaceRole.OWNER, job_title=JobTitle.HEAD.value)
            )
            await session.execute(
                update(Membership)
                .where(Membership.id == actor[0])
                .values(role=WorkspaceRole.ADMIN, job_title=JobTitle.HEAD.value)
            )
            entry = AuditEntry(
                org_id,
                AuditAction.OWNER_TRANSFERRED,
                actor[0],
                "membership",
                target_id,
                "owner",
            )
            await self._audit.record(session, entry)
            await self._outbox.add(
                session,
                MemberRoleChanged(org_id=org_id, membership_id=target_id, role=WorkspaceRole.OWNER),
            )
            await self._outbox.add(
                session,
                MemberRoleChanged(org_id=org_id, membership_id=actor[0], role=WorkspaceRole.ADMIN),
            )
