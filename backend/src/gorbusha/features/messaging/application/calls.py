"""A call from its first ring to its one line in the thread (ADR 0112).

The registry decides, this service tells everyone: both accounts' sockets, the devices with
no cabinet open, and the conversation, where every call leaves exactly one service message
from the caller, whoever hung up and even if nobody did.
"""

from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any, Final, Literal
from uuid import UUID

import structlog

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.messaging.application.call_registry import CallRegistry
from gorbusha.features.messaging.application.conversation_models import Actor, Parties
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.message_sending import IncomingMessage
from gorbusha.features.messaging.application.messages import Messages
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.application.receipts import Receipts
from gorbusha.features.messaging.contracts.call_alerts import CALL_ALERTS, CallAlert, CallPhase
from gorbusha.features.messaging.domain.calls import RING_FOR, CallFacts, CallOutcome
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.messaging.infrastructure.call_signals import CallSignals
from gorbusha.features.workspaces.contracts import AccountKind

log = structlog.stdlib.get_logger(__name__)
PHASES: Final[dict[CallOutcome, CallPhase]] = {
    CallOutcome.MISSED: "missed",
    CallOutcome.DECLINED: "over",
    CallOutcome.ENDED: "over",
}


class Calls:
    """Starts, answers, keeps and ends the messenger's calls."""

    def __init__(
        self,
        parts: MessagingParts,
        messages: Messages,
        conversations: Conversations,
        signals: CallSignals,
    ) -> None:
        self._ports = parts.ports
        self._topics = parts.topics
        self._messages = messages
        self._conversations = conversations
        self._receipts = Receipts(parts)
        self._registry = CallRegistry(parts.transactions)
        self._signals = signals

    async def invite(
        self, actor: Actor, parties: Parties, ids: tuple[UUID, UUID], frame: dict[str, Any]
    ) -> None:
        """Ring the other account: its open cabinets now, its other devices through push."""
        conversation_id, call_id = ids
        facts = await self._conversations.get(actor, conversation_id)
        if facts.counterpart.blocked:
            raise AppError("conversation_blocked", HTTPStatus.FORBIDDEN)
        media = "video" if frame.get("media") == "video" else "audio"
        call, forgotten = await self._registry.start(actor, conversation_id, call_id, media)
        for old in forgotten:
            await self._over(old, parties)
        await self._signals.open(call.id, frame)
        await self._topics.call(parties, frame)
        await self._alert(call, parties, "ringing")

    async def candidate(self, parties: Parties, frame: dict[str, Any]) -> None:
        """Pass a network candidate on, and keep it for a device that has yet to connect."""
        await self._signals.add(UUID(frame["call_id"]), frame)
        await self._topics.call(parties, frame)

    async def answer(
        self, actor: Actor, parties: Parties, call_id: UUID, frame: dict[str, Any]
    ) -> None:
        """Connect the first device that answered; the others hear it and stop ringing."""
        call = await self._registry.answer(actor, call_id, frame.get("device"))
        await self._signals.close(call_id)
        await self._topics.call(parties, frame)
        await self._alert(call, parties, "over")

    async def hang_up(self, actor: Actor, parties: Parties, frame: dict[str, Any]) -> None:
        """End the call for everyone; a repeat, or an unknown call, only stops the ringing."""
        call = await self._registry.hang_up(actor, UUID(frame["call_id"]))
        if call is None:
            return
        await self._over(call, parties, frame)

    async def alive(self, actor: Actor, call_id: UUID) -> None:
        """This side still holds the call."""
        await self._registry.alive(actor, call_id)

    async def waiting(self, actor: Actor) -> list[dict[str, Any]]:
        """The frames of calls ringing at this account, for a socket that has just opened."""
        found: list[dict[str, Any]] = []
        for call in await self._registry.ringing(actor):
            found.extend(await self._signals.frames(call.id))
        return found

    async def sweep(self) -> int:
        """End the calls nobody answered or holds, and write the messages left unwritten."""
        done = 0
        for due in await self._registry.due():
            call = await self._registry.expire(due)
            if call is None:
                continue
            actor = _caller(call)
            await self._over(call, await self._conversations.parties(actor, call.conversation_id))
            done += 1
        if done:
            log.info("Звонки без ответа и без связи закрыты", count=done)
        return done

    async def purge(self) -> None:
        """Forget the registry's month-old rows."""
        await self._registry.purge()

    async def _over(
        self, call: CallFacts, parties: Parties, frame: dict[str, Any] | None = None
    ) -> None:
        """Tell both sides how the call ended and leave its line in the thread."""
        await self._signals.close(call.id)
        outcome = call.outcome or CallOutcome.ENDED
        end = {
            "type": "call.end",
            "conversation_id": str(call.conversation_id),
            "call_id": str(call.id),
            "media": call.media,
            **(frame or {}),
            "outcome": outcome.value,
            "duration": call.duration,
        }
        await self._topics.call(parties, end)
        await self._alert(call, parties, PHASES[outcome])
        await self._record(call, outcome)

    async def _record(self, call: CallFacts, outcome: CallOutcome) -> None:
        body: dict[str, object] = {
            "media": call.media,
            "status": outcome.value,
            "duration": call.duration,
        }
        message = IncomingMessage(f"call-{call.id}", MessageKind.CALL, body)
        try:
            sent = await self._messages.send(_caller(call), call.conversation_id, message)
        except AppError as refused:
            # Беседу успели заблокировать: строки о звонке в ней не будет, повторять незачем.
            log.info("Строка о звонке не записана", call_id=str(call.id), error_code=refused.code)
        else:
            if call.answerer_user_id is not None:
                # Тот, кто говорил, о звонке уже знает: непрочитанным его строка не считается.
                reader = _side(call, call.callee_org_id, call.answerer_user_id)
                await self._receipts.read_next(reader, call.conversation_id, sent.seq)
        await self._registry.recorded(call)

    async def _alert(self, call: CallFacts, parties: Parties, phase: CallPhase) -> None:
        panel: Literal["dashboard", "store"] = (
            "store" if call.callee_org_id == call.store_org_id else "dashboard"
        )
        await self._ports.get(CALL_ALERTS).notify(
            CallAlert(
                call_id=call.id,
                conversation_id=call.conversation_id,
                recipient_org_id=call.callee_org_id,
                recipient_panel=panel,
                caller_name=parties.name_of(call.caller_org_id),
                media="video" if call.media == "video" else "audio",
                phase=phase,
                expires_at=call.deadline_at or datetime.now(UTC) + RING_FOR,
            )
        )


def _side(call: CallFacts, org_id: UUID, user_id: UUID) -> Actor:
    store = org_id == call.store_org_id
    return Actor(org_id, user_id, AccountKind.STORE if store else AccountKind.SUPPLIER)


def _caller(call: CallFacts) -> Actor:
    return _side(call, call.caller_org_id, call.caller_user_id)
