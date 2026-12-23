"""Accepting an invitation: the signed-in person it is addressed to joins the account (ADR 0076)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.access.accounts import AccountStatus, JobTitle
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.workspaces.application.invitations import InvitationWiring, profile_of
from gorbusha.features.workspaces.contracts import AuditAction, AuditEntry
from gorbusha.features.workspaces.contracts.events import JoinChannel, MemberJoined
from gorbusha.features.workspaces.domain.invitations import (
    InvalidInvitationTokenError,
    InvitationToken,
)
from gorbusha.features.workspaces.domain.memberships import MembershipState
from gorbusha.features.workspaces.infrastructure.access_records import Invitation
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)


@dataclass(frozen=True, slots=True)
class AcceptedInvitation:
    """The membership an accepted invitation produced."""

    org_id: UUID
    membership_id: UUID
    job_title: JobTitle


class InvitationAcceptance:
    """Turns an invitation into the membership of the person it names."""

    def __init__(self, wiring: InvitationWiring) -> None:
        self._transactions = wiring.transactions
        self._ports = wiring.ports
        self._outbox = wiring.outbox
        self._audit = wiring.audit

    async def accept(self, principal: Principal, token_text: str) -> AcceptedInvitation:
        """Accept the invitation addressed to the signed-in person."""
        try:
            token = InvitationToken.parse(token_text)
        except InvalidInvitationTokenError as error:
            raise AppError("invitation_not_found", HTTPStatus.NOT_FOUND) from error
        profile = await profile_of(self._transactions, self._ports, principal)
        if profile is None or profile.email is None:
            raise AppError("forbidden", HTTPStatus.FORBIDDEN)
        async with self._transactions.begin(
            TenancyScope(principal.user_id), read_only=True
        ) as session:
            invitation = await session.scalar(
                select(Invitation).where(Invitation.token_sha256 == token.digest())
            )
        if invitation is None:
            raise AppError("invitation_not_found", HTTPStatus.NOT_FOUND)
        if invitation.email.casefold() != profile.email.casefold():
            raise AppError("invitation_email_mismatch", HTTPStatus.FORBIDDEN)
        if invitation.accepted_at is not None:
            raise AppError("invitation_used", HTTPStatus.CONFLICT)
        if invitation.expires_at <= datetime.now(UTC):
            raise AppError("invitation_expired", HTTPStatus.GONE)
        await self._require_active(principal, invitation.org_id)
        job_title = JobTitle(invitation.job_title)
        membership_id = await self._accept_membership(principal, invitation)
        return AcceptedInvitation(
            org_id=invitation.org_id, membership_id=membership_id, job_title=job_title
        )

    async def _accept_membership(self, principal: Principal, invitation: Invitation) -> UUID:
        """Lock the invitation, create or restore the membership and mark it accepted."""
        now = datetime.now(UTC)
        org_id = invitation.org_id
        async with self._transactions.begin(TenancyScope(principal.user_id, org_id)) as session:
            locked = await session.scalar(
                select(Invitation).where(Invitation.id == invitation.id).with_for_update()
            )
            if locked is None or locked.accepted_at is not None:
                raise AppError("invitation_used", HTTPStatus.CONFLICT)
            if locked.expires_at <= now:
                raise AppError("invitation_expired", HTTPStatus.GONE)
            membership_id = await _membership_for(session, principal, org_id, locked, now)
            await session.execute(
                update(Invitation)
                .where(Invitation.id == invitation.id)
                .values(accepted_at=now, accepted_membership_id=membership_id)
            )
            await self._audit.record(
                session,
                AuditEntry(
                    org_id,
                    AuditAction.MEMBER_JOINED,
                    membership_id,
                    "membership",
                    membership_id,
                    JoinChannel.INVITATION,
                ),
            )
            await self._outbox.add(
                session,
                MemberJoined(
                    org_id=org_id,
                    user_id=principal.user_id,
                    membership_id=membership_id,
                    via=JoinChannel.INVITATION,
                ),
            )
        return membership_id

    async def _require_active(self, principal: Principal, org_id: UUID) -> None:
        """A frozen or pending account accepts no new member."""
        async with self._transactions.begin(
            TenancyScope(principal.user_id, org_id), read_only=True
        ) as session:
            status = await session.scalar(
                select(Organization.status).where(Organization.id == org_id)
            )
        if status is None:
            raise AppError("invitation_not_found", HTTPStatus.NOT_FOUND)
        if AccountStatus(status) is not AccountStatus.ACTIVE:
            raise AppError("account_blocked", HTTPStatus.FORBIDDEN)


async def _membership_for(
    session: AsyncSession,
    principal: Principal,
    org_id: UUID,
    invitation: Invitation,
    now: datetime,
) -> UUID:
    """Create the membership, or bring a removed one back; an active one conflicts."""
    job_title = JobTitle(invitation.job_title)
    permissions = invitation.permissions
    role = "admin" if job_title is JobTitle.HEAD else "member"
    existing = (
        await session.execute(
            select(Membership.id, Membership.state).where(
                Membership.org_id == org_id, Membership.user_id == principal.user_id
            )
        )
    ).first()
    if existing is not None and existing[1] in {
        MembershipState.ACTIVE,
        MembershipState.HIDDEN,
    }:
        raise AppError("membership_conflict", HTTPStatus.CONFLICT)
    if existing is not None:
        membership_id = existing[0]
        await session.execute(
            update(Membership)
            .where(Membership.id == membership_id)
            .values(
                state=MembershipState.ACTIVE,
                role=role,
                job_title=job_title.value,
                permissions=permissions,
                joined_at=now,
                removed_at=None,
                removal_reason=None,
            )
        )
        return membership_id
    membership_id = new_id()
    await session.execute(
        insert(Membership).values(
            id=membership_id,
            org_id=org_id,
            user_id=principal.user_id,
            role=role,
            job_title=job_title.value,
            permissions=permissions,
        )
    )
    return membership_id
