"""The doubles a turn's tests run with (agent step 5a): the model, the `agent` queue, the plan's
terms, the person's profile and the meetings a page can show.

The model is a script of pieces, holding the first calls at a gate when asked or pausing before
each piece; the queue drives a sent turn at once in the background unless it holds it to play a
lost worker, or hands it to the real `agent` queue when given its sender (the load test).
"""

import asyncio
import uuid
from collections.abc import AsyncIterator, Callable, Collection, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.calls import CallContext, ModelRef, ModelRoute, Provider
from gorbusha.core.ai.requests import ChatRequest
from gorbusha.core.ai.results import ChatDelta, ChatResult, Usage
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.agent.application.after_turn import ThreadTask
from gorbusha.features.agent.application.clarifications import ClarificationPayload
from gorbusha.features.agent.application.run_continuation import ContinuePayload
from gorbusha.features.agent.application.run_engine import RunEngine
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.billing.contracts import ModelTier, TokenDecision, TokenRoute
from gorbusha.features.identity.contracts import AccountProfile
from gorbusha.features.notes.contracts import MeetingChoice, MeetingFacts, TranscriptPage
from gorbusha.features.workspaces.contracts import Viewer

WAIT: Final = 15.0
type Script = list[ChatDelta] | Callable[[ChatRequest], list[ChatDelta]]


@dataclass
class ScriptedModel:
    """Answers every call with its pieces; `gate` holds it before each piece when cleared."""

    pieces: list[ChatDelta] = field(
        default_factory=lambda: [
            ChatDelta(text="Hello"),
            ChatDelta(text=", world."),
            ChatDelta(
                finish_reason="stop",
                usage=Usage(input_tokens=12, output_tokens=3, reported_cost_usd=Decimal("0.0012")),
                model=ModelRef(Provider.OPENROUTER, "probe/leo"),
            ),
        ]
    )
    # Свой сценарий на каждый вызов по порядку, последний — для остальных; пусто — `pieces`.
    # Сценарий-функция читает запрос: так модель берёт ссылку из прочитанного результата.
    scripts: list[Script] = field(default_factory=list)
    gate: asyncio.Event = field(default_factory=asyncio.Event)
    # Сколько первых вызовов после первого куска ждут открытых ворот; остальные идут сразу.
    held_calls: int = 0
    failure: Exception | None = None
    # Отказ после ответа для отдельных вызовов по порядку: пусто — берётся `failure`.
    failures: list[Exception | None] = field(default_factory=list)
    # Пауза перед каждым куском, секунды: так нагрузочный тест играет поток настоящей модели.
    pause: float = 0.0
    calls: list[ChatRequest] = field(default_factory=list)
    # Кто платит каждый вызов: человек или платформенный счёт оператора.
    contexts: list[CallContext] = field(default_factory=list)
    # Какие модели просил каждый вызов: маршрут studio или прежний стандартный.
    routes: list[ModelRoute] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.gate.set()

    async def stream_chat(
        self, context: CallContext, route: ModelRoute, request: ChatRequest
    ) -> AsyncIterator[ChatDelta]:
        """The script, piece by piece."""
        self.routes.append(route)
        self.contexts.append(context)
        held = len(self.calls) < self.held_calls
        script = self.scripts[min(len(self.calls), len(self.scripts) - 1)] if self.scripts else None
        pieces = self.pieces if script is None else script(request) if callable(script) else script
        self.calls.append(request)
        for index, piece in enumerate(pieces):
            if held and index > 0:
                await self.gate.wait()
            if self.pause:
                await asyncio.sleep(self.pause)
            yield piece
        if self.failures:
            failure = self.failures[min(len(self.calls) - 1, len(self.failures) - 1)]
        else:
            failure = self.failure
        if failure is not None:
            raise failure


@dataclass
class InlineQueue:
    """The `agent` queue: a sent turn runs at once, or waits while `hold` plays a lost worker."""

    engine: RunEngine | None = None
    hold: bool = False
    fail: bool = False
    sent: list[TurnPayload] = field(default_factory=list)
    continued: list[ContinuePayload] = field(default_factory=list)
    clarifications: list[ClarificationPayload] = field(default_factory=list)
    running: list[asyncio.Task[None]] = field(default_factory=list)
    # Отправитель настоящей очереди `agent`: ход уходит в её поток Valkey и ждёт воркера.
    sender: TaskSender | None = None

    async def send(
        self,
        task: TaskDeclaration[Any],
        payload: TurnPayload | ContinuePayload | ClarificationPayload,
    ) -> str:
        """Run the turn, continuation or answered question in the background."""
        if self.fail:
            raise TimeoutError("очередь недоступна")
        if isinstance(payload, ClarificationPayload):
            self.clarifications.append(payload)
            if not self.hold and self.engine is not None:
                self.running.append(asyncio.create_task(self.engine.resume_clarification(payload)))
            return str(uuid.uuid4())
        if isinstance(payload, ContinuePayload):
            self.continued.append(payload)
            if not self.hold and self.engine is not None:
                self.running.append(asyncio.create_task(self.engine.continue_run(payload)))
            return str(uuid.uuid4())
        self.sent.append(payload)
        if self.sender is not None:
            return await self.sender.send(task, payload)
        if not self.hold and self.engine is not None:
            self.running.append(asyncio.create_task(self.engine.run(payload)))
        return str(uuid.uuid4())

    async def settle(self) -> None:
        """Wait for every turn and continuation sent so far to end."""
        while not all(task.done() for task in self.running):
            await asyncio.wait_for(asyncio.gather(*self.running), WAIT)


@dataclass
class Terms:
    """The plan's token decision, who consents to cross-border transfer and who lets their
    conversations help improve the models."""

    route: TokenRoute = TokenRoute.WITHIN_ALLOWANCE
    consenting: set[uuid.UUID] = field(default_factory=set)
    improving: set[uuid.UUID] = field(default_factory=set)

    async def decision(self, user_id: uuid.UUID, tier: ModelTier) -> TokenDecision:
        """The route the test set."""
        del user_id, tier
        return TokenDecision(self.route)

    async def cross_border(self, session: AsyncSession, user_id: uuid.UUID) -> bool:
        """Whether the person consented."""
        del session
        return user_id in self.consenting

    async def improve_models(self, session: AsyncSession, user_id: uuid.UUID) -> bool:
        """Whether the person lets their conversations help improve the models."""
        del session
        return user_id in self.improving


@dataclass
class Profiles:
    """Each person's profile as identity gives it: a name, a language and a time zone."""

    zones: dict[uuid.UUID, str] = field(default_factory=dict)
    languages: dict[uuid.UUID, str] = field(default_factory=dict)

    async def profile(self, session: AsyncSession, user_id: uuid.UUID) -> AccountProfile | None:
        """The person's profile."""
        del session
        language = self.languages.get(user_id, "en")
        return AccountProfile("Anna Petrova", language, self.zones.get(user_id, "Europe/Berlin"))

    async def names(
        self, session: AsyncSession, user_ids: Collection[uuid.UUID]
    ) -> Mapping[uuid.UUID, str]:
        """Every person is Anna here."""
        del session
        return dict.fromkeys(user_ids, "Anna Petrova")


@dataclass
class Meetings:
    """Meetings the person may read: only those the test shows."""

    shown: dict[uuid.UUID, MeetingFacts] = field(default_factory=dict)

    async def facts(
        self, session: AsyncSession, viewer: Viewer, meeting_ids: Collection[uuid.UUID]
    ) -> Mapping[uuid.UUID, MeetingFacts]:
        """The shown ones among the ids."""
        del session, viewer
        return {key: self.shown[key] for key in meeting_ids if key in self.shown}

    async def recent(
        self, session: AsyncSession, viewer: Viewer, limit: int
    ) -> tuple[MeetingChoice, ...]:
        """The shown meetings as a picker lists them."""
        del session, viewer
        return tuple(
            MeetingChoice(facts.meeting_id, facts.title, facts.started_at)
            for facts in list(self.shown.values())[:limit]
        )

    async def readable(
        self, session: AsyncSession, viewer: Viewer, meeting_ids: Collection[uuid.UUID]
    ) -> frozenset[uuid.UUID]:
        """The shown ones among the ids."""
        return frozenset(await self.facts(session, viewer, meeting_ids))

    async def transcript(
        self, viewer: Viewer, meeting_id: uuid.UUID, cursor: str | None, limit: int
    ) -> TranscriptPage:
        """No transcript is read before Leo's tools."""
        del viewer, meeting_id, cursor, limit
        return TranscriptPage((), None)


@dataclass
class SentTasks:
    """The default queue: what the code under test sent to it, by task name."""

    sent: list[tuple[str, ThreadTask]] = field(default_factory=list)

    async def send(self, task: TaskDeclaration[ThreadTask], payload: ThreadTask) -> str:
        """Keep the task."""
        self.sent.append((task.name, payload))
        return str(uuid.uuid4())


@dataclass
class Utility:
    """The utility model: answers each call with the next of its answers."""

    answers: list[str] = field(default_factory=list)
    finish: str = "stop"
    requests: list[ChatRequest] = field(default_factory=list)

    async def chat(
        self, context: CallContext, route: ModelRoute, request: ChatRequest
    ) -> ChatResult:
        """The next answer."""
        del context
        self.requests.append(request)
        return ChatResult(self.answers.pop(0), (), self.finish, route.primary, Usage())


ADMIN_SESSION: Final = "admin-session"


class AdminSession:
    """The admin's session: the cookie `admin-session` is a live one."""

    async def admitted(self, cookie: str | None) -> bool:
        """Whether the cookie is the bench's admin session."""
        return cookie == ADMIN_SESSION
