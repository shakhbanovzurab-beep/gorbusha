"""A card approved by voice (Leo §8.4; Q-6 decided by the owner, ADR 0070 LV-D6).

A write in a voice exchange becomes a card as in a text turn, and Leo reads it back from the
server's rendering — the words the person also sees. A card the rule left standard (reversible
or compensable, after no one else's text) may then be approved by voice, and only when all
hold: the voice model calls `core.confirm` for that card, the person's phrase began after the
card was read back — a word said before the read-back, the request that made the card among
them, is never its answer, whatever the model does — and every bound judge (decisions'
`voice.approval`) finds that phrase, as the server transcribed it, a clear approval of what
was read back. No judge, a judge that cannot find a yes yet (no active version), a judge
in doubt, a card with a warning, one not read back in this conversation, one no longer waiting
— the card stays on the screen; Leo asks for a spoken yes only when a yes could be found. An
approval by voice goes the screen's way: one conditional update, the audit, the worker, with
`approved_via = voice`; the conversation's socket is then told, so the screen re-reads the card
and the data it changed.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import structlog
from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.action_cards import ActionCards
from gorbusha.features.agent.application.action_decisions import ActionDecisions
from gorbusha.features.agent.application.action_rows import items_of
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.contracts.voice import (
    VOICE_APPROVAL_JUDGE,
    HeardPhrase,
    VoiceApprovalFacts,
    VoiceApprovalJudge,
)
from gorbusha.features.agent.domain.actions import ApprovedVia
from gorbusha.features.agent.domain.friction import Friction
from gorbusha.features.agent.infrastructure.run_records import AgentActionRecord
from gorbusha.features.agent.infrastructure.voice_prompts import (
    AWAIT_REPLY,
    CARD_BY_VOICE,
    CARD_ON_SCREEN,
    CONFIRMED,
    NOT_APPROVED,
    NOT_WAITING,
    SCREEN_ONLY,
)
from gorbusha.features.identity.contracts import Principal

log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ReadBack:
    """A card as Leo read it back, when, and whether it may be approved by voice."""

    action_id: UUID
    words: str
    by_voice: bool
    # Когда прочтение ушло голосовой модели: ответ на карточку — только фраза, начатая позже.
    at: datetime

    def told(self) -> dict[str, str]:
        """What the voice model reads about the card."""
        note = CARD_BY_VOICE if self.by_voice else CARD_ON_SCREEN
        return {"action_id": str(self.action_id), "read_back": self.words, "next": note}


@dataclass(frozen=True, slots=True)
class Confirmation:
    """The answer `core.confirm` gives the voice model, the card it approved, if any, and
    whether the person's words were simply not a clear yes."""

    answer: str
    approved: UUID | None = None
    unclear: bool = False


class VoiceApproval:
    """Reads cards back and approves them by voice."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        cards: ActionCards,
        decisions: ActionDecisions,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._cards = cards
        self._decisions = decisions

    async def ready(self) -> bool:
        """Whether cards may go by voice in a conversation opening now: a judge is bound and
        every bound judge can find a clear yes."""
        judges = self._judges()
        return bool(judges) and all([await judge.ready() for judge in judges])

    async def read_back(
        self, payload: TurnPayload, action_id: UUID, *, by_voice: bool, at: datetime
    ) -> ReadBack:
        """The card in the person's words; by voice only when standard and the conversation
        takes approvals by voice."""
        async with self._transactions.begin(payload.scope(), read_only=True) as session:
            record = await session.get(AgentActionRecord, action_id)
        if record is None:
            return ReadBack(action_id, "", by_voice=False, at=at)
        items = items_of(record)
        words = "\n".join(self._cards.words(item, payload.language) for item in items)
        standard = record.friction == Friction.STANDARD and len(items) == 1
        return ReadBack(action_id, words, by_voice=standard and by_voice, at=at)

    async def confirm(
        self,
        person: Principal,
        terms: TurnPayload,
        read: ReadBack | None,
        heard: HeardPhrase,
    ) -> Confirmation:
        """The answer to `core.confirm`: approved and carried out, or why nothing was done."""
        if read is None or not read.by_voice:
            return Confirmation(told(SCREEN_ONLY))
        # Порядок — правило кода, не судьи: фраза, начатая до прочтения карточки (сама просьба,
        # слова поверх Leo до результата), ответом на неё не бывает, и судью о ней не спрашивают.
        if heard.began_at is None or heard.began_at <= read.at:
            log.info("Голосовое одобрение до ответа человека", action_id=str(read.action_id))
            return Confirmation(told(AWAIT_REPLY))
        facts = VoiceApprovalFacts(
            read_back=read.words, utterance=heard.text.strip(), language=terms.language,
            scope=terms.scope(), cross_border_consent=terms.cross_border_consent,
            action_id=read.action_id,
        )  # fmt: skip
        judges = self._judges()
        verdicts = [await judge.approved(facts) for judge in judges]
        if not facts.utterance or not judges or not all(v is True for v in verdicts):
            log.info("Голосовое одобрение не принято", action_id=str(read.action_id))
            return Confirmation(told(NOT_APPROVED), unclear=True)
        async with self._transactions.begin(person.scope(), read_only=True) as session:
            nonce = await session.scalar(
                select(AgentActionRecord.nonce).where(AgentActionRecord.id == read.action_id)
            )
        if nonce is None:
            return Confirmation(told(NOT_WAITING))
        try:
            decided = await self._decisions.approve(
                person, read.action_id, nonce, ApprovedVia.VOICE
            )
        except AppError as refused:
            log.info(
                "Голосовое одобрение опоздало", action_id=str(read.action_id), code=refused.code
            )
            return Confirmation(told(NOT_WAITING))
        answer = json.dumps({"status": decided.record.status, "next": CONFIRMED})
        return Confirmation(answer, read.action_id)

    def _judges(self) -> tuple[VoiceApprovalJudge, ...]:
        return self._ports.all(VOICE_APPROVAL_JUDGE)


def told(note: str) -> str:
    """An answer of `core.confirm` that did nothing."""
    return json.dumps({"status": "not_done", "next": note})


def action_of(arguments: str) -> UUID | None:
    """The card `core.confirm` names; None for arguments that name none."""
    try:
        named = json.loads(arguments).get("action_id")
        return UUID(named) if isinstance(named, str) else None
    except ValueError, AttributeError:
        return None
