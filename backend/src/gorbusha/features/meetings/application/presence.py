"""Which open calls are meetings going on: the ones the room's owner is in (meetings plan §3.5).

The SFU opens a room when somebody reaches the lobby, and guests may wait in it for the
organizer, so an open call alone is not a meeting. The SFU says who is in the room now; the
meeting began when the owner first joined, so a reload of the owner's page does not restart it.
A room the SFU does not answer for is kept if its owner has joined, its count unknown.
Leo's notes follow the same rule: their recording waits for the owner's first join.
"""

import asyncio
from collections.abc import Sequence
from dataclasses import replace
from uuid import UUID

from gorbusha.features.meetings.application.room_reads import RoomView
from gorbusha.features.meetings.domain.principals import Principal, principal_of
from gorbusha.features.meetings.domain.video_server import (
    SfuParticipant,
    VideoServer,
    VideoUnavailableError,
)


async def with_owner(server: VideoServer, views: Sequence[RoomView]) -> list[RoomView]:
    """The rooms whose owner is in the call now, with its start and how many are in it."""
    seats = await asyncio.gather(*(_seats(server, view.room.lk_room_name) for view in views))
    found = (_going_on(view, people) for view, people in zip(views, seats, strict=True))
    return [view for view in found if view is not None]


async def owner_in_room(server: VideoServer, lk_room_name: str, owner_id: UUID) -> bool:
    """Whether the SFU sees the room's owner in it now; False when it does not answer."""
    people = await _seats(server, lk_room_name) or ()
    owner = Principal.of_user(owner_id)
    return any(principal_of(person.identity) == owner for person in people)


async def _seats(server: VideoServer, lk_room_name: str) -> Sequence[SfuParticipant] | None:
    try:
        return await server.participants(lk_room_name)
    except VideoUnavailableError:
        return None


def _going_on(view: RoomView, people: Sequence[SfuParticipant] | None) -> RoomView | None:
    """The room with its meeting's facts, or None when its owner is not in it."""
    call = view.call
    if call is None:
        return None
    first = call.owner_joined_at
    if people is None:
        return None if first is None else replace(view, call=replace(call, started_at=first))
    owner = Principal.of_user(view.room.owner_id)
    seated = [(principal_of(person.identity), person.joined_at) for person in people]
    joined = [at for principal, at in seated if principal == owner]
    if not joined:
        return None
    # Вебхук о входе мог ещё не дойти: тогда начало — вход, который видит SFU.
    started_at = min(joined if first is None else [first, *joined])
    count = sum(1 for principal, _ in seated if principal is not None)
    return replace(view, call=replace(call, started_at=started_at, participants=count))
