"""One-to-one call signalling between the two accounts of a conversation (G4.4, ADR 0112).

The server passes SDP and ICE through and never sees media: WebRTC encrypts it with
DTLS-SRTP between the two browsers. It also cannot stand between them unnoticed: the caller
commits to a random number in the invitation, the callee answers with its own, and only then
the caller reveals the first one over the encrypted data channel; both derive the call's
emoji from the two fingerprints and the two numbers, so a relay that swaps a fingerprint has
one guess in 2^24 and no way to search for a match beforehand.

What the server does decide is the call itself: which device answered, whether anybody did
and how long it lasted (`application/calls.py`).
"""

import re
from typing import Any, Final
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.messaging.application.calls import Calls
from gorbusha.features.messaging.application.conversation_models import Actor, Parties
from gorbusha.features.messaging.application.realtime import MessageTopics
from gorbusha.features.messaging.channels.ws_frames import uuid_of
from gorbusha.features.messaging.domain.calls import DEVICE_MAX

SDP_MAX: Final = 20_000
CANDIDATE_MAX: Final = 2_000
# `call.restart` и `call.restarted` — новое предложение и ответ того же звонка после смены сети.
RELAYED: Final = frozenset({"call.restart", "call.restarted"})
CALL_FRAMES: Final = RELAYED | {
    "call.invite", "call.answer", "call.ice", "call.decline", "call.end", "call.alive",
}  # fmt: skip
CANDIDATE_FIELDS: Final = ("candidate", "sdpMid", "sdpMLineIndex", "usernameFragment")
HEX: Final = re.compile(r"[0-9a-f]{32,64}")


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
    device = frame.get("device")
    if isinstance(device, str) and 0 < len(device) <= DEVICE_MAX:
        relay["device"] = device
    for name in ("commit", "nonce"):
        value = frame.get(name)
        if isinstance(value, str) and HEX.fullmatch(value):
            relay[name] = value
    sdp = frame.get("sdp")
    if sdp is not None:
        # Обрезанное описание хуже отсутствующего: браузер отверг бы его уже у собеседника.
        if not isinstance(sdp, str) or len(sdp) > SDP_MAX:
            raise ValueError("sdp is not a bounded string")
        relay["sdp"] = sdp
    candidate = frame.get("candidate")
    if isinstance(candidate, dict):
        relay["candidate"] = _candidate(candidate)
    return relay


def _candidate(value: dict[str, Any]) -> dict[str, Any]:
    """An ICE candidate's own fields; anything else a client adds is dropped."""
    kept: dict[str, Any] = {name: value[name] for name in CANDIDATE_FIELDS if name in value}
    if any(isinstance(item, (dict, list)) for item in kept.values()):
        raise ValueError("candidate field is not a scalar")
    if len(str(kept.get("candidate", ""))) > CANDIDATE_MAX:
        raise ValueError("candidate is too long")
    return kept


class CallRelay:
    """Hands a call's frames to the service that owns them, or straight to the other side."""

    def __init__(self, topics: MessageTopics, calls: Calls) -> None:
        self._topics = topics
        self._calls = calls

    async def relay(
        self, actor: Actor, parties: Parties, frame: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Act on one frame; a refusal comes back as the frame its sender must hear."""
        relay = relay_frame(actor, parties, frame)
        try:
            await self._act(actor, parties, relay)
        except AppError as refused:
            return {
                "type": "call.refused",
                "conversation_id": relay["conversation_id"],
                "call_id": relay["call_id"],
                "code": refused.code,
            }
        return None

    async def _act(self, actor: Actor, parties: Parties, relay: dict[str, Any]) -> None:
        call_id = UUID(relay["call_id"])
        match relay["type"]:
            case "call.invite":
                ids = (UUID(relay["conversation_id"]), call_id)
                await self._calls.invite(actor, parties, ids, relay)
            case "call.answer":
                await self._calls.answer(actor, parties, call_id, relay)
            case "call.ice":
                await self._calls.candidate(parties, relay)
            case "call.alive":
                await self._calls.alive(actor, call_id)
            case "call.decline" | "call.end":
                await self._calls.hang_up(actor, parties, relay)
            case _:
                await self._topics.call(parties, relay)
