"""One open voice conversation: its terms, its calls and the exchanges it records (ADR 0070)."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Final
from uuid import UUID

from gorbusha.core.agent_tools.context import Taint
from gorbusha.core.ai.requests import TextPart, ToolCall, ToolSchema
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.injection_watch import injection_watch
from gorbusha.features.agent.application.memory_context import MemoryContext
from gorbusha.features.agent.application.run_work import RunWork
from gorbusha.features.agent.application.threads import Threads
from gorbusha.features.agent.application.tool_offer import TurnOffer, TurnRouting
from gorbusha.features.agent.application.tool_parts import ToolParts
from gorbusha.features.agent.application.tool_round import ToolRound
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.application.voice_approval import (
    ReadBack,
    VoiceApproval,
    action_of,
    told,
)
from gorbusha.features.agent.application.voice_emitter import VoiceEmitter
from gorbusha.features.agent.application.voice_questions import ASK_USER_WIRE, ask_aloud
from gorbusha.features.agent.application.voice_records import (
    VoiceRecord,
    open_voice_run,
    record_exchange,
)
from gorbusha.features.agent.contracts.voice import HeardPhrase, VoiceEvents, VoiceExchange
from gorbusha.features.agent.domain.core_tools import LOAD_TOOLSET
from gorbusha.features.agent.infrastructure.turn_graph import ModelAnswer
from gorbusha.features.agent.infrastructure.voice_prompts import (
    CONFIRM_SCHEMA,
    CONFIRM_TOOL,
    NOT_APPROVED,
    STILL_UNCLEAR,
)
from gorbusha.features.identity.contracts import Principal

# Сессия голоса задаёт инструменты один раз: догрузка наборов ей не подходит.
FIXED_SESSION_SKIPS: Final = frozenset({LOAD_TOOLSET})
# Ответов «не ясно да» на одну карточку, после которых Leo больше не переспрашивает.
UNCLEAR_REPLIES: Final = 2


@dataclass(frozen=True, slots=True)
class VoiceParts:
    """What voice conversations work with."""

    transactions: Transactions
    ports: PortDirectory
    threads: Threads
    routing: TurnRouting
    tools: ToolParts
    outbox: EventOutbox
    approval: VoiceApproval
    # Память хода: её блок под ключевой границей — тот же, что в голове текстового хода.
    memory: MemoryContext


@dataclass(slots=True)
class Exchange:
    """The exchange in progress: its terms, its work, and whether its run is written."""

    payload: TurnPayload
    work: RunWork
    run_open: bool = False


@dataclass(slots=True)
class VoiceTalk:
    """An open conversation; `exchange` is the one in progress, if any."""

    parts: VoiceParts
    person: Principal
    terms: TurnPayload
    offer: TurnOffer
    instruction: str
    clock: Callable[[], datetime]
    exchange: Exchange | None = None
    # Вызовы и запись обмена идут по одному: строка прогона пишется один раз.
    turn: asyncio.Lock = field(default_factory=asyncio.Lock)
    # Карточки, которые Leo прочёл вслух в этом разговоре: подтвердить голосом можно только их.
    read: dict[UUID, ReadBack] = field(default_factory=dict)
    # Судья мог найти «да», когда разговор открылся: только тогда Leo просит подтвердить голосом.
    by_voice: bool = False
    # Сколько раз ответ на карточку не был ясным «да»: со второго раза — только экран.
    unclear: dict[UUID, int] = field(default_factory=dict)
    # Заражение разговора и его метки: модель Live помнит прочитанное до конца сессии.
    taint: tuple[Taint, tuple[str, ...]] = (Taint.NONE, ())

    @property
    def thread_id(self) -> UUID:
        """The thread the exchanges go to."""
        return self.terms.thread_id

    @property
    def cross_border_consent(self) -> bool:
        """Whether the person consented to cross-border transfer, as read at the start."""
        return self.terms.cross_border_consent

    @property
    def tools(self) -> tuple[ToolSchema, ...]:
        """Every allowed toolset whole, without the ones a fixed session cannot use, and
        `core.confirm` while a judge of spoken approval is bound."""
        offered = tuple(
            schema
            for schema in self.offer.schemas()
            if (tool := self.offer.tool(schema.name)) is not None
            and tool.spec.name not in FIXED_SESSION_SKIPS
        )
        return (*offered, CONFIRM_SCHEMA) if self.by_voice else offered

    def current(self) -> Exchange:
        """The exchange in progress, begun now when there is none."""
        if self.exchange is None:
            payload = self.terms.model_copy(
                update={
                    "run_id": new_id(), "question_id": new_id(), "reply_id": new_id(),
                    "started_at": self.clock(),
                }
            )  # fmt: skip
            determinism = (
                {} if payload.determinism is None else payload.determinism.model_dump(mode="json")
            )
            work = RunWork(offer=self.offer, determinism=determinism,
                           watch=injection_watch(self.parts.ports, payload))  # fmt: skip
            work.taint, work.taint_sources = self.taint[0], list(self.taint[1])
            self.exchange = Exchange(payload, work)
        return self.exchange

    async def call(
        self, call: tuple[str, str, str], events: VoiceEvents, *, heard: HeardPhrase
    ) -> str:
        """One tool call of the voice model, answered as a text turn's round answers it; a
        card it made is read back, and `core.confirm` approves one by the person's words."""
        call_id, name, arguments = call
        if name == CONFIRM_TOOL:
            read = self.read.get(action_of(arguments) or new_id())
            confirmed = await self.parts.approval.confirm(self.person, self.terms, read, heard)
            if confirmed.approved is not None:
                await events.decided(confirmed.approved)
            if read is not None and confirmed.unclear:
                return self.unclear_again(read)
            return confirmed.answer
        async with self.turn:
            exchange = self.current()
            if not exchange.run_open:
                await open_voice_run(
                    self.parts.transactions, exchange.payload, self.offer.routing()
                )
                exchange.run_open = True
            if name == ASK_USER_WIRE:
                return await ask_aloud(self.offer, exchange.work, events, arguments)
            answer = ModelAnswer(
                text="", finish_reason="tool_calls", usage=None, first_token_ms=None,
                tool_calls=(ToolCall(call_id, name, arguments),),
            )  # fmt: skip
            work = exchange.work
            work.answers.append(answer)
            cards = len(work.cards)
            run = (exchange.payload, work, VoiceEmitter(events))
            produced = await ToolRound(self.parts.tools, run).run(work.round_number, answer)
            await work.settle_judgements()
            # Правку, которую Leo внёс сам, голос не зачитывает на одобрение: она уже сделана.
            made = [action for action in work.cards[cards:] if action not in work.done]
            self.taint = (work.taint, tuple(work.taint_sources))
        replied = produced[-1].parts
        told: dict[str, object] = {
            "result": replied[0].text if replied and isinstance(replied[0], TextPart) else ""
        }
        for action_id in made:
            self.read[action_id] = await self.parts.approval.read_back(
                exchange.payload, action_id, by_voice=self.by_voice, at=self.clock()
            )
            told["card"] = self.read[action_id].told()
        return json.dumps(told, ensure_ascii=False)

    def unclear_again(self, read: ReadBack) -> str:
        """Ask once more after the first unclear reply; after the second, the screen only."""
        times = self.unclear.get(read.action_id, 0) + 1
        self.unclear[read.action_id] = times
        if times < UNCLEAR_REPLIES:
            return told(NOT_APPROVED)
        self.read[read.action_id] = replace(read, by_voice=False)
        return told(STILL_UNCLEAR)

    async def record(self, exchange: VoiceExchange) -> None:
        """Write the exchange to the thread and begin the next one fresh."""
        async with self.turn:
            current = self.current()
            self.exchange = None
            record = VoiceRecord(current.payload, current.work, current.run_open)
            await record_exchange((self.parts.transactions, self.parts.outbox), record, exchange)
