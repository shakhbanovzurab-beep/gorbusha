"""The complaint HTTP shapes (moderation plan)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.complaints.application.facts import (
    AttachmentFacts,
    ComplaintDetailFacts,
    ComplaintFacts,
    EventFacts,
)


class ComplaintAttachmentOut(BaseModel):
    id: UUID
    name: str
    size_bytes: int
    content_type: str
    url: str | None


class ComplaintEventOut(BaseModel):
    id: UUID
    kind: str
    body: str
    internal: bool
    actor_name: str
    created_at: datetime


class ComplaintOut(BaseModel):
    id: UUID
    reference: str
    number: int
    home: str
    account_id: UUID
    submitted_by: UUID
    reporter_name: str
    reporter_email: str
    target_type: str
    target_id: UUID
    target_name: str
    reason: str
    description: str
    status: str
    resolution: str
    attachments: list[ComplaintAttachmentOut]
    created_at: datetime
    updated_at: datetime


class ComplaintDetailOut(BaseModel):
    complaint: ComplaintOut
    events: list[ComplaintEventOut]


class ComplaintPageOut(BaseModel):
    items: list[ComplaintOut]
    counts: dict[str, int]


class AdminComplaintDetailOut(ComplaintDetailOut):
    target_status: str | None
    target_owner_id: UUID | None
    target_history: list[ComplaintOut]


def attachment_out(facts: AttachmentFacts) -> ComplaintAttachmentOut:
    return ComplaintAttachmentOut(
        id=facts.id,
        name=facts.name,
        size_bytes=facts.size_bytes,
        content_type=facts.content_type,
        url=facts.url,
    )


def complaint_out(facts: ComplaintFacts) -> ComplaintOut:
    return ComplaintOut(
        id=facts.id,
        reference=facts.reference,
        number=facts.number,
        home=facts.home,
        account_id=facts.account_id,
        submitted_by=facts.submitted_by,
        reporter_name=facts.reporter_name,
        reporter_email=facts.reporter_email,
        target_type=facts.target_type,
        target_id=facts.target_id,
        target_name=facts.target_name,
        reason=facts.reason,
        description=facts.description,
        status=facts.status,
        resolution=facts.resolution,
        attachments=[attachment_out(item) for item in facts.attachments],
        created_at=facts.created_at,
        updated_at=facts.updated_at,
    )


def event_out(facts: EventFacts) -> ComplaintEventOut:
    return ComplaintEventOut(
        id=facts.id,
        kind=facts.kind,
        body=facts.body,
        internal=facts.internal,
        actor_name=facts.actor_name,
        created_at=facts.created_at,
    )


def detail_out(facts: ComplaintDetailFacts) -> ComplaintDetailOut:
    return ComplaintDetailOut(
        complaint=complaint_out(facts.complaint),
        events=[event_out(item) for item in facts.events],
    )


def admin_detail_out(facts: ComplaintDetailFacts) -> AdminComplaintDetailOut:
    return AdminComplaintDetailOut(
        complaint=complaint_out(facts.complaint),
        events=[event_out(item) for item in facts.events],
        target_status=facts.target_status,
        target_owner_id=facts.target_owner_id,
        target_history=[complaint_out(item) for item in facts.target_history],
    )
