"""Account invitations: create, list and revoke (G0.5c, ADR 0076).

An invitation is one-time and bound to the address it names. The link's secret exists only
in the mail; the database keeps its SHA-256. The invited person may read and accept only
their own invitation before membership, through the narrow `accept_own_invitation` policy.
"""

import secrets
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.access.accounts import JobTitle, Permission
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.email.messages import ADDRESS, EmailKind, OutgoingEmail
from gorbusha.core.email.port import EmailPort
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER, AccountProfile, Principal
from gorbusha.features.workspaces.application.team import Team
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_TEAM_LIMIT,
    AuditAction,
    AuditEntry,
    AuditLog,
)
from gorbusha.features.workspaces.domain.accounts import JOB_TITLE_LABELS
from gorbusha.features.workspaces.domain.invitations import (
    INVITATION_LIFETIME,
    InvitationToken,
    expires_at,
)
from gorbusha.features.workspaces.domain.memberships import STANDING
from gorbusha.features.workspaces.emails.invitation import INVITATION_MAIL_KEY
from gorbusha.features.workspaces.infrastructure.access_records import Invitation
from gorbusha.features.workspaces.infrastructure.organization_records import Membership


@dataclass(frozen=True, slots=True)
class InvitationFacts:
    """A pending invitation as the team screen lists it."""

    id: UUID
    email: str
    job_title: JobTitle
    sent_at: datetime
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class InvitationWiring:
    """The services an invitation needs; one argument keeps the constructor small."""

    transactions: Transactions
    team: Team
    ports: PortDirectory
    outbox: EventOutbox
    audit: AuditLog
    email: EmailPort
    base_url: str


@dataclass(frozen=True, slots=True)
class _InvitationDraft:
    """Everything one invitation writes, gathered before the transaction."""

    org_id: UUID
    membership_id: UUID
    invitation_id: UUID
    email: str
    role: str
    job_title: JobTitle
    permissions: Collection[Permission] | None
    token: InvitationToken
    now: datetime
    account_name: str
    locale: str


class Invitations:
    """Creates, lists and revokes account invitations."""

    def __init__(self, wiring: InvitationWiring) -> None:
        self._transactions = wiring.transactions
        self._team = wiring.team
        self._ports = wiring.ports
        self._audit = wiring.audit
        self._email = wiring.email
        self._base_url = wiring.base_url.rstrip("/")

    async def create(
        self,
        principal: Principal,
        role_hint: str | None,
        email: str,
        job_title: JobTitle,
        permissions: Collection[Permission] | None = None,
    ) -> InvitationFacts:
        """Invite an address to the current account with a job title and its rights."""
        address = email.strip()
        if not ADDRESS.fullmatch(address):
            raise AppError("email_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        membership = await self._team.current(principal, role_hint)
        _require_team(membership.permissions)
        facts = await self._team.read(principal, role_hint)
        profile = await profile_of(self._transactions, self._ports, principal)
        now = datetime.now(UTC)
        draft = _InvitationDraft(
            org_id=membership.org_id,
            membership_id=membership.membership_id,
            invitation_id=new_id(),
            email=address,
            role="admin" if job_title is JobTitle.HEAD else "member",
            job_title=job_title,
            permissions=permissions,
            token=InvitationToken.from_random(secrets.token_bytes(32)),
            now=now,
            account_name=facts.account.name,
            locale=profile.language if profile is not None else "en",
        )
        async with self._transactions.begin(
            TenancyScope(principal.user_id, membership.org_id)
        ) as session:
            await self._ensure_capacity(session, membership.org_id, address, now)
            await self._issue(session, draft)
        return InvitationFacts(
            id=draft.invitation_id,
            email=address,
            job_title=job_title,
            sent_at=now,
            expires_at=expires_at(now),
        )

    async def _ensure_capacity(
        self, session: AsyncSession, org_id: UUID, address: str, now: datetime
    ) -> None:
        """Refuse a duplicate pending address or a team that is already full."""
        pending = await session.scalar(
            select(Invitation.id).where(
                Invitation.org_id == org_id,
                Invitation.accepted_at.is_(None),
                Invitation.expires_at > now,
                Invitation.email.ilike(address),
            )
        )
        if pending is not None:
            raise AppError("invitation_exists", HTTPStatus.CONFLICT)
        taken = await session.scalar(
            select(func.count()).where(
                Membership.org_id == org_id,
                Membership.state.in_([state.value for state in STANDING]),
            )
        )
        invited = await session.scalar(
            select(func.count()).where(
                Invitation.org_id == org_id,
                Invitation.accepted_at.is_(None),
                Invitation.expires_at > now,
            )
        )
        if (taken or 0) + (invited or 0) >= ACCOUNT_TEAM_LIMIT:
            raise AppError("team_full", HTTPStatus.CONFLICT)

    async def _issue(self, session: AsyncSession, draft: _InvitationDraft) -> None:
        """Write the invitation, its audit entry and its mail."""
        await session.execute(
            insert(Invitation).values(
                id=draft.invitation_id,
                org_id=draft.org_id,
                email=draft.email,
                role=draft.role,
                job_title=draft.job_title.value,
                permissions=(
                    None
                    if draft.permissions is None
                    else sorted(permission.value for permission in draft.permissions)
                ),
                token_sha256=draft.token.digest(),
                invited_by_membership_id=draft.membership_id,
                sent_at=draft.now,
                expires_at=expires_at(draft.now),
            )
        )
        await self._audit.record(
            session,
            AuditEntry(
                draft.org_id,
                AuditAction.MEMBER_INVITED,
                draft.membership_id,
                "invitation",
                draft.invitation_id,
                draft.job_title.value,
            ),
        )
        await self._email.enqueue(
            session,
            OutgoingEmail(
                recipient=draft.email,
                kind=EmailKind.ACCOUNT,
                template=INVITATION_MAIL_KEY,
                locale=draft.locale,
                params={
                    "account": draft.account_name,
                    "job_title": JOB_TITLE_LABELS[draft.job_title],
                    "days": INVITATION_LIFETIME.days,
                },
                secrets={
                    "link": f"{self._base_url}/app/invitations/{draft.token.value}",
                },
            ),
        )

    async def pending(
        self, principal: Principal, role_hint: str | None
    ) -> tuple[InvitationFacts, ...]:
        """The pending invitations of the current account."""
        membership = await self._team.current(principal, role_hint)
        _require_team(membership.permissions)
        now = datetime.now(UTC)
        async with self._transactions.begin(
            TenancyScope(principal.user_id, membership.org_id), read_only=True
        ) as session:
            rows = (
                await session.execute(
                    select(Invitation)
                    .where(
                        Invitation.org_id == membership.org_id,
                        Invitation.accepted_at.is_(None),
                        Invitation.expires_at > now,
                    )
                    .order_by(Invitation.sent_at)
                )
            ).scalars()
            return tuple(_facts(row) for row in rows)

    async def revoke(
        self, principal: Principal, role_hint: str | None, invitation_id: UUID
    ) -> None:
        """Withdraw a pending invitation; its link stops working immediately."""
        membership = await self._team.current(principal, role_hint)
        _require_team(membership.permissions)
        async with self._transactions.begin(
            TenancyScope(principal.user_id, membership.org_id)
        ) as session:
            removed = await session.scalar(
                delete(Invitation)
                .where(
                    Invitation.id == invitation_id,
                    Invitation.org_id == membership.org_id,
                    Invitation.accepted_at.is_(None),
                )
                .returning(Invitation.id)
            )
            if removed is None:
                raise AppError("invitation_not_found", HTTPStatus.NOT_FOUND)
            await self._audit.record(
                session,
                AuditEntry(
                    membership.org_id,
                    AuditAction.INVITATION_REVOKED,
                    membership.membership_id,
                    "invitation",
                    invitation_id,
                ),
            )


async def profile_of(
    transactions: Transactions, ports: PortDirectory, principal: Principal
) -> AccountProfile | None:
    """The signed-in person's profile."""
    async with transactions.begin(TenancyScope(principal.user_id), read_only=True) as session:
        return await ports.get(ACCOUNT_PROFILE_READER).profile(session, principal.user_id)


def _require_team(permissions: frozenset[Permission]) -> None:
    if Permission.TEAM not in permissions:
        raise AppError("forbidden", HTTPStatus.FORBIDDEN)


def _facts(invitation: Invitation) -> InvitationFacts:
    return InvitationFacts(
        id=invitation.id,
        email=invitation.email,
        job_title=JobTitle(invitation.job_title),
        sent_at=invitation.sent_at,
        expires_at=invitation.expires_at,
    )
