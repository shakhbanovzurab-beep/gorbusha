"""The SFU as a test sets it: its rooms, their sessions, its egresses."""

import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta

from gorbusha.features.meetings.domain.joining import Grants
from gorbusha.features.meetings.domain.video_server import (
    BucketTarget,
    EgressReport,
    PassRequest,
    RoomSpec,
    SessionPass,
    SfuParticipant,
    SfuRoom,
    SfuWebhook,
    VideoUnavailableError,
    WebhookRejectedError,
)

NOW = datetime(2026, 10, 27, 12, tzinfo=UTC)


@dataclass
class SfuDouble:
    """The SFU as the test sets it: its rooms, their sessions and whether it answers."""

    rooms_held: dict[str, SfuRoom] = field(default_factory=dict)
    sessions: dict[str, list[SfuParticipant]] = field(default_factory=dict)
    deleted: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)
    published: list[tuple[str, str, bytes]] = field(default_factory=list)
    egress_reports: dict[str, EgressReport] = field(default_factory=dict)
    targets: dict[str, BucketTarget] = field(default_factory=dict)
    grants: dict[str, Grants] = field(default_factory=dict)
    up: bool = True

    def _answering(self) -> None:
        if not self.up:
            raise VideoUnavailableError

    async def create_room(self, spec: RoomSpec) -> SfuRoom:
        """The room, made once."""
        self._answering()
        room = self.rooms_held.setdefault(
            spec.name,
            SfuRoom(
                spec.name, f"RM_{uuid.uuid4().hex[:12]}", 0, spec.metadata, NOW,
                spec.max_participants,
            ),
        )  # fmt: skip
        self.metadata[spec.name] = spec.metadata
        return room

    async def rooms(self, names: Collection[str] = ()) -> Sequence[SfuRoom]:
        """The rooms held, named ones only when asked."""
        self._answering()
        return [room for name, room in self.rooms_held.items() if not names or name in names]

    async def delete_room(self, name: str) -> None:
        """End the room."""
        self._answering()
        self.deleted.append(name)
        self.rooms_held.pop(name, None)
        self.sessions.pop(name, None)

    async def participants(self, room_name: str) -> Sequence[SfuParticipant]:
        """The room's sessions."""
        self._answering()
        return list(self.sessions.get(room_name, []))

    async def set_metadata(self, room_name: str, metadata: str) -> bool:
        """Replace the metadata of a held room."""
        self._answering()
        if room_name not in self.rooms_held:
            return False
        self.metadata[room_name] = metadata
        return True

    async def remove_participant(self, room_name: str, identity: str) -> bool:
        """Drop a session."""
        self._answering()
        before = self.sessions.get(room_name, [])
        self.sessions[room_name] = [item for item in before if item.identity != identity]
        return len(before) != len(self.sessions[room_name])

    async def publish(self, room_name: str, topic: str, payload: bytes) -> bool:
        """Keep what was published to a held room."""
        self._answering()
        if room_name not in self.rooms_held:
            return False
        self.published.append((room_name, topic, payload))
        return True

    async def set_attributes(
        self, room_name: str, identity: str, attributes: Mapping[str, str]
    ) -> bool:
        """Change a session's attributes; an empty value removes one."""
        self._answering()
        for index, item in enumerate(self.sessions.get(room_name, [])):
            if item.identity == identity:
                merged = {**item.attributes, **attributes}
                kept = {key: value for key, value in merged.items() if value}
                self.sessions[room_name][index] = replace(item, attributes=kept)
                return True
        return False

    async def set_grants(self, room_name: str, identity: str, grants: Grants) -> bool:
        """Remember a session's new rights."""
        self._answering()
        self.grants[identity] = grants
        return any(item.identity == identity for item in self.sessions.get(room_name, []))

    def session_pass(self, request: PassRequest, now: datetime) -> SessionPass:
        """A readable pass: the room and the identity; the rights are remembered."""
        self._answering()
        self.grants[request.identity] = request.grants
        token = f"{request.room_name}|{request.identity}"
        return SessionPass(
            token=token, url="wss://rtc.example", expires_at=now + timedelta(minutes=10)
        )

    def verify_webhook(self, body: bytes, authorization: str | None) -> SfuWebhook:
        """No webhook in these tests."""
        del body, authorization
        raise WebhookRejectedError

    async def record(self, room_name: str, target: BucketTarget) -> str:
        """A started recording's egress."""
        self._answering()
        egress_id = f"EG_{uuid.uuid4().hex[:12]}"
        self.egress_reports[egress_id] = EgressReport(egress_id, room_name, "EGRESS_STARTING")
        self.targets[egress_id] = target
        return egress_id

    async def record_track(self, room_name: str, track_sid: str, target: BucketTarget) -> str:
        """A started channel's egress."""
        self._answering()
        egress_id = f"EG_{uuid.uuid4().hex[:12]}"
        self.egress_reports[egress_id] = EgressReport(egress_id, room_name, "EGRESS_STARTING")
        self.targets[egress_id] = replace(target, key=f"{target.key}/{track_sid}")
        return egress_id

    async def stop_egress(self, egress_id: str) -> None:
        """Mark the egress ending."""
        self._answering()
        report = self.egress_reports[egress_id]
        self.egress_reports[egress_id] = replace(report, status="EGRESS_ENDING")

    async def egresses(
        self, room_name: str | None = None, *, active: bool = True
    ) -> Sequence[EgressReport]:
        """The egresses not over, or every one it knows when `active` is off."""
        self._answering()
        running = {"EGRESS_STARTING", "EGRESS_ACTIVE", "EGRESS_ENDING"}
        return [
            report
            for report in self.egress_reports.values()
            if (report.status in running or not active) and room_name in {None, report.room_name}
        ]

    async def egress(self, egress_id: str) -> EgressReport | None:
        """One egress as last set."""
        self._answering()
        return self.egress_reports.get(egress_id)

    async def ping(self) -> None:
        """Answer when up."""
        self._answering()

    def seat(self, room_name: str, identities: Sequence[str]) -> None:
        """Put sessions in a held room."""
        self.sessions[room_name] = [
            SfuParticipant(identity=identity, name="Гость", joined_at=NOW, attributes={})
            for identity in identities
        ]
        held = self.rooms_held[room_name]
        self.rooms_held[room_name] = SfuRoom(
            held.name, held.sid, len(identities), held.metadata, NOW, held.max_participants
        )
