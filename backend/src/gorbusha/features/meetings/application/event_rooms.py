"""Rooms made for calendar events (`meetings.room_links`, B5).

A scheduled event may ask for a video room; the room is made once per event and owner, its
link is the invitation, and the event keeps the room's id. A second request for the same
event answers the room already made, so a retried save never opens a second one. A closed room
never opens again: an event asking after its room closed gets a new room and a new link. The
room carries the event's title, so renaming the event renames the meeting.
"""

from uuid import UUID

import structlog
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.meetings.contracts import RoomLink, RoomNotFoundError
from gorbusha.features.meetings.domain.invites import new_invite_token, room_link
from gorbusha.features.meetings.domain.rooms import RoomState, new_livekit_name
from gorbusha.features.meetings.infrastructure.room_records import RoomRecord

log = structlog.stdlib.get_logger(__name__)


class EventRooms:
    """The rooms of calendar events, in the caller's transaction."""

    def __init__(self, origin: str) -> None:
        self._origin = origin

    async def open_for_event(
        self,
        session: AsyncSession,
        owner_id: UUID,
        org_id: UUID | None,
        event_ref: str,
        title: str | None,
    ) -> RoomLink:
        """The event's open room, made once per owner and event; a closed one is replaced."""
        await session.execute(
            update(RoomRecord)
            .where(
                RoomRecord.owner_id == owner_id,
                RoomRecord.event_ref == event_ref,
                RoomRecord.state == RoomState.CLOSED.value,
            )
            .values(event_ref=None)
        )
        await session.execute(
            insert(RoomRecord)
            .values(
                id=new_id(),
                owner_id=owner_id,
                org_id=org_id,
                title=title,
                lk_room_name=new_livekit_name(),
                invite_token=new_invite_token(),
                event_ref=event_ref,
            )
            .on_conflict_do_nothing(
                index_elements=[RoomRecord.owner_id, RoomRecord.event_ref],
                index_where=RoomRecord.event_ref.is_not(None),
            )
        )
        record = await session.scalar(
            select(RoomRecord).where(
                RoomRecord.owner_id == owner_id, RoomRecord.event_ref == event_ref
            )
        )
        if record is None:
            message = "комната события не найдена после создания"
            raise RuntimeError(message)
        log.info("Комната события открыта", room_id=str(record.id), event_ref=event_ref)
        return RoomLink(
            record.id, room_link(self._origin, record.invite_token), RoomState(record.state)
        )

    async def rename(
        self, session: AsyncSession, owner_id: UUID, room_id: UUID, title: str
    ) -> None:
        """Give an event's room the event's title; a room of no event keeps its own."""
        await session.execute(
            update(RoomRecord)
            .where(
                RoomRecord.id == room_id,
                RoomRecord.owner_id == owner_id,
                RoomRecord.event_ref.is_not(None),
                RoomRecord.title.is_distinct_from(title),
            )
            .values(title=title, updated_at=func.now())
        )

    async def link(self, session: AsyncSession, owner_id: UUID, room_id: UUID) -> RoomLink:
        """The owner's room's link and state; `RoomNotFoundError` for any other room."""
        record = await session.scalar(
            select(RoomRecord).where(RoomRecord.id == room_id, RoomRecord.owner_id == owner_id)
        )
        if record is None:
            raise RoomNotFoundError
        return RoomLink(
            record.id, room_link(self._origin, record.invite_token), RoomState(record.state)
        )
