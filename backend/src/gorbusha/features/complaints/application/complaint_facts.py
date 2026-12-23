"""Complaint rows as the person's and the admin's screens read them."""

from collections.abc import Mapping, Sequence
from http import HTTPStatus
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.complaints.application.facts import (
    AttachmentFacts,
    ComplaintFacts,
    EventFacts,
)
from gorbusha.features.complaints.domain.complaints import reference
from gorbusha.features.complaints.infrastructure.records import (
    Complaint,
    ComplaintAttachment,
    ComplaintEvent,
)


def complaint_facts(
    row: Complaint,
    attachments: Sequence[ComplaintAttachment] = (),
    urls: Mapping[UUID, str] | None = None,
) -> ComplaintFacts:
    """One complaint; its files carry links only when they were made."""
    return ComplaintFacts(
        id=row.id,
        reference=reference(row.number),
        number=row.number,
        account_id=row.account_id,
        submitted_by=row.submitted_by,
        reporter_name=row.reporter_name,
        reporter_email=row.reporter_email,
        target_type=row.target_type,
        target_id=row.target_id,
        target_name=row.target_name,
        reason=row.reason,
        description=row.description,
        status=row.status,
        resolution=row.resolution,
        attachments=tuple(
            AttachmentFacts(
                id=item.id,
                name=item.name,
                size_bytes=item.size_bytes,
                content_type=item.content_type,
                url=None if urls is None else urls.get(item.id),
            )
            for item in attachments
        ),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def event_facts(row: ComplaintEvent) -> EventFacts:
    """One step of the complaint's history."""
    return EventFacts(
        id=row.id,
        kind=row.kind,
        body=row.body,
        internal=row.internal,
        actor_name=row.actor_name,
        created_at=row.created_at,
    )


def not_found() -> AppError:
    """The refusal of an unknown complaint."""
    return AppError("complaint_not_found", HTTPStatus.NOT_FOUND)
