"""Invitation routes: create, list, revoke and accept (G0.5c)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.workspaces.application.invitations import (
    AcceptedInvitation,
    InvitationFacts,
    Invitations,
)
from gorbusha.features.workspaces.domain.accounts import JobTitle, Permission


class InvitationDraft(BaseModel):
    email: str
    job_title: JobTitle
    permissions: list[Permission] | None = None


class InvitationView(BaseModel):
    id: UUID
    email: str
    job_title: str
    sent_at: datetime
    expires_at: datetime


class InvitationList(BaseModel):
    items: list[InvitationView]


class AcceptedInvitationView(BaseModel):
    account_id: UUID
    membership_id: UUID
    job_title: str


def invitation_view(facts: InvitationFacts) -> InvitationView:
    return InvitationView(
        id=facts.id,
        email=facts.email,
        job_title=facts.job_title.value,
        sent_at=facts.sent_at,
        expires_at=facts.expires_at,
    )


def accepted_view(facts: AcceptedInvitation) -> AcceptedInvitationView:
    return AcceptedInvitationView(
        account_id=facts.org_id,
        membership_id=facts.membership_id,
        job_title=facts.job_title.value,
    )


def build_invitations_router(invitations: Invitations, ports: PortDirectory) -> APIRouter:
    """The account's invitations and their acceptance."""
    router = APIRouter(prefix="/v1", tags=["accounts"])
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    @router.post("/account/team/invitations", status_code=201)
    async def invite(
        body: InvitationDraft,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> InvitationView:
        """Invite an address with a job title; the link is sent by e-mail."""
        facts = await invitations.create(
            person, portal_role, body.email, body.job_title, body.permissions
        )
        return invitation_view(facts)

    @router.get("/account/team/invitations")
    async def pending_invitations(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> InvitationList:
        """The pending invitations of the current account."""
        facts = await invitations.pending(person, portal_role)
        return InvitationList(items=[invitation_view(item) for item in facts])

    @router.delete("/account/team/invitations/{invitation_id}", status_code=204)
    async def revoke_invitation(
        invitation_id: UUID,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> None:
        """Withdraw a pending invitation; its link stops working."""
        await invitations.revoke(person, portal_role, invitation_id)

    @router.post("/account/invitations/{token}/accept")
    async def accept_invitation(
        token: str,
        person: Annotated[Principal, Depends(person_dependency)],
    ) -> AcceptedInvitationView:
        """Accept the invitation addressed to the signed-in person."""
        facts = await invitations.accept(person, token)
        return accepted_view(facts)

    return router
