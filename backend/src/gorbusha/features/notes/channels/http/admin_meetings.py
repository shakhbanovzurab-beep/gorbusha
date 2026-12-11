"""Support's deleted meetings of a person (`/v1/admin/users/{user_id}/notes*`, MT-D8).

The admin session gates both routes. The admin names the person (on the account's card): the list
pages the meetings deleted within the last 7 days, the latest first, and a restore brings one back,
shared nowhere. Both are audited; an account in its deletion window answers 409
`account_deletion_scheduled` to both. Errors: `hidden_meeting_not_found`, `invalid_cursor`.
"""

from datetime import datetime
from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from gorbusha.core.pagination.page import Page, PageParameters
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import require_admin
from gorbusha.features.notes.application.support_meetings import SupportMeetings


class HiddenMeetingOut(BaseModel):
    """A deleted meeting support may still restore."""

    id: UUID
    title: str
    started_at: datetime
    seconds: int
    deleted_at: datetime


def build_admin_meetings_router(support: SupportMeetings, ports: PortDirectory) -> APIRouter:
    """Support's routes over deleted meetings."""
    router = APIRouter(
        prefix="/v1/admin/users", tags=["admin"], dependencies=[Depends(require_admin(ports))]
    )

    @router.get("/{user_id}/notes")
    async def list_hidden_meetings(user_id: UUID, page: PageParameters) -> Page[HiddenMeetingOut]:
        """The person's meetings deleted within the last 7 days."""
        found = await support.of_person(user_id, page)
        return Page(
            items=[
                HiddenMeetingOut(
                    id=m.meeting_id, title=m.title, started_at=m.started_at, seconds=m.seconds,
                    deleted_at=m.deleted_at,
                )
                for m in found.items
            ],
            next_cursor=found.next_cursor,
        )  # fmt: skip

    @router.post("/{user_id}/notes/{meeting_id}/restore", status_code=HTTPStatus.NO_CONTENT)
    async def restore_meeting(user_id: UUID, meeting_id: UUID) -> Response:
        """Bring a deleted meeting back, shared nowhere."""
        await support.restore(user_id, meeting_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    return router
