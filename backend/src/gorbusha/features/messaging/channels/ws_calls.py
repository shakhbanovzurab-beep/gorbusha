"""One-to-one call signalling relayed between the two accounts of a conversation (G4.4).

The server passes SDP and ICE through and never sees media: WebRTC encrypts it with
DTLS-SRTP between the two browsers. Each side derives the call's emoji key from both DTLS
fingerprints, so a relay that swapped a fingerprint shows the two people different emoji
(ADR 0099). A finished call leaves one service message in the thread.
"""

from typing import Any, Final
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.messaging.application.conversation_models import Actor, Parties
from gorbusha.features.messaging.application.message_sending import IncomingMessage
from gorbusha.features.messaging.application.messages import Messages
from gorbusha.features.messaging.application.realtime import MessageTopics
from gorbusha.features.messaging.channels.ws_frames import uuid_of
from gorbusha.features.messaging.domain.messages import MessageKind

SDP_MAX: Final = 20_000
CALL_FRAMES: Final = frozenset(
    {"call.invite", "call.answer", "call.ice", "call.decline", "call.end"}
)
OUTCOMES: Final = frozenset({"ended", "missed", "declined"})


def relay_frame(actor: Actor, parties: Parties, frame: dict[str, Any]) -> dict[str, Any]:
    """The frame the other side receives: only the fields a call needs, bounded."""
    relay: dict[str, Any] = {
        "type": str(frame["type"]),
        "conversation_id": str(uuid_of(frame.get("conversation_id"))),
        "call_id": str(uuid_of(frame.get("call_id"))),
        "from": str(actor.org_id),
        "from_name": parties.name_of(actor.org_id),
    }
    media = frame.get("media")
    if media is not None:
        relay["media"] = "video" if media == "video" else "audio"
    sdp = frame.get("sdp")
    if isinstance(sdp, str):
        relay["sdp"] = sdp[:SDP_MAX]
    candidate = frame.get("candidate")
    if isinstance(candidate, dict):
        relay["candidate"] = candidate
    outcome = frame.get("outcome")
    if outcome in OUTCOMES:
        relay["outcome"] = outcome
    duration = frame.get("duration")
    if isinstance(duration, int) and not isinstance(duration, bool):
        relay["duration"] = max(0, min(duration, 86_400))
    return relay


class CallRelay:
    """Relays a call's signals and records how it ended."""

    def __init__(self, topics: MessageTopics, messages: Messages) -> None:
        self._topics = topics
        self._messages = messages

    async def relay(self, actor: Actor, parties: Parties, frame: dict[str, Any]) -> None:
        """Send the signal to both accounts; a decline or an end leaves a service message."""
        relay = relay_frame(actor, parties, frame)
        await self._topics.call(parties, relay)
        if relay["type"] in {"call.decline", "call.end"}:
            await self._record(actor, UUID(relay["conversation_id"]), relay)

    async def _record(self, actor: Actor, conversation_id: UUID, relay: dict[str, Any]) -> None:
        """Leave one service message in the thread; signalling still succeeds if it cannot."""
        outcome = "declined" if relay["type"] == "call.decline" else str(relay.get("outcome"))
        if outcome not in OUTCOMES:
            outcome = "ended"
        media = "video" if relay.get("media") == "video" else "audio"
        body = {"media": media, "status": outcome, "duration": int(relay.get("duration", 0))}
        try:
            await self._messages.send(
                actor,
                conversation_id,
                IncomingMessage(f"call-{relay['call_id']}-{outcome}", MessageKind.CALL, body),
            )
        except AppError:
            return
