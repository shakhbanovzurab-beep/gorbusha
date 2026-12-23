"""A thread's title and summary, written by a model after a turn (Leo §7.3; step 5b).

The title: after the first answer, while the person has not renamed the thread, a few words in
the language of the person's first message replace the question's first line. Leo's own model
writes it without reasoning, the utility model when that gives none (`title_models.py`). The
summary, by the utility model: the messages `folding.py` picks go into it in portions, each
building on the summary before; it always opens with the thread's first question, so a long
thread never loses what it was about. The model reads the conversation between markers, as text
to summarise and never as instructions. Each write is conditional on what it read: a rename or
another compaction meanwhile wins, and a repeat changes nothing. A model that failed, refused or
wrote nothing or half leaves the thread as it was, logged: the messages wait for the next turn.
"""

import secrets
from typing import Any, Final, Protocol, cast

import structlog
from sqlalchemy import CursorResult, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.ai.calls import CallContext, CallOrigin, ModelRoute
from gorbusha.core.ai.errors import AiCallError
from gorbusha.core.ai.requests import ChatMessage, ChatRequest, ReasoningEffort, Role, TextPart
from gorbusha.core.ai.results import ChatResult
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.after_turn import QUESTION_TITLE, ThreadTask
from gorbusha.features.agent.application.thread_lines import opening, unfolded
from gorbusha.features.agent.application.title_models import ModelCall, TitleModels
from gorbusha.features.agent.domain.budgets import SEGMENT_CAPS, Segment
from gorbusha.features.agent.domain.context import clip
from gorbusha.features.agent.domain.folding import (
    PORTION_TOKENS,
    SPEAKERS,
    portion,
    to_fold,
)
from gorbusha.features.agent.domain.operator import payer_of
from gorbusha.features.agent.domain.threads import (
    ThreadRuleError,
    clean_title,
)
from gorbusha.features.agent.domain.wrapper import BOUNDARY_BYTES, Label, boundary, wrap
from gorbusha.features.agent.infrastructure.prompts import FIRST_QUESTION, SUMMARY_TASK, TITLE_TASK
from gorbusha.features.agent.infrastructure.thread_records import (
    AgentThreadRecord,
)
from gorbusha.features.agent.infrastructure.turn_graph import LENGTH_FINISH, REFUSED_FINISH
from gorbusha.features.identity.contracts import CONSENT_READER

THREAD = AgentThreadRecord
FIRST_TOKENS: Final = 300
TITLE_LINE_TOKENS: Final = 3_000
# Само название — до десятка токенов; потолок оставляет место модели, которая не умеет не
# рассуждать: Gemini 3.8 Flash изредка тратит на это около 300 (замер 2026-12-22).
TITLE_TOKENS: Final = 512
# 250 слов — до тысячи токенов в любом из языков; остальное — рассуждению служебной модели:
# Gemini 3.8 Flash тратит на него около 900, и при 1 000 от сводки оставалось 34–60 слов, при
# 1 500 обрывалась одна из трёх (замер 2026-12-23).
SUMMARY_TOKENS: Final = 4_000
# Кавычки и точки, которыми модель любит обрамлять заголовок.
TITLE_TRIM: Final = "\"'«»“”„.!"
TITLE_META: Final = ("person ", "user ", "leo ", "assistant ", "conversation ", "the conversation ")
log = structlog.stdlib.get_logger(__name__)


def model_title(answer: str) -> str | None:
    """A title a model returned, or None for an empty, cut or meta fragment."""
    try:
        title = clean_title(answer.strip().strip(TITLE_TRIM))
    except ThreadRuleError:
        return None
    if len(title) < 4 or title.casefold().startswith(TITLE_META):
        return None
    return title


class ChatModel(Protocol):
    """The provider port's chat, as the thread's care uses it."""

    async def chat(
        self, context: CallContext, route: ModelRoute, request: ChatRequest
    ) -> ChatResult:
        """The model's whole answer."""
        ...


class ThreadCare:
    """Titles and summaries of the person's threads."""

    def __init__(
        self,
        transactions: Transactions,
        model: tuple[ChatModel, ModelRoute | None],
        ports: PortDirectory,
        titles: TitleModels,
    ) -> None:
        self._transactions = transactions
        self._ai, self._route = model
        self._titles = titles
        self._ports = ports

    async def title(self, task: ThreadTask) -> None:
        """Name a thread after its first answer, unless the person renamed it."""
        async with self._transactions.begin(task.scope(), read_only=True) as session:
            thread = await session.get(THREAD, task.thread_id)
            if thread is None or thread.title_source != QUESTION_TITLE:
                return
            first = await opening(session, thread)
            consent = await self._consent(session, task)
        if len(first) < 2:
            return
        transcript = "\n\n".join(
            f"{SPEAKERS[line.role]}: {clip(line.text, TITLE_LINE_TOKENS)}" for line in first
        )
        title = await self._named(task, transcript, consent=consent)
        if title is None:
            return
        async with self._transactions.begin(task.scope()) as session:
            await session.execute(
                update(THREAD)
                .where(THREAD.id == task.thread_id, THREAD.title_source == QUESTION_TITLE)
                .values(title=title, title_source="model")
            )

    async def _named(self, task: ThreadTask, transcript: str, *, consent: bool) -> str | None:
        """The first title a model gives: Leo's, then the utility model's."""
        for call in await self._titles.calls(task):
            model = call.route.primary.model
            result = await self._ask(
                (task, f"title:{task.thread_id}:{model}"),
                (TITLE_TASK, transcript),
                (TITLE_TOKENS, consent),
                call,
                reasoning=ReasoningEffort.NONE,
            )
            if result is None:
                continue
            title = None if result.finish_reason == LENGTH_FINISH else model_title(result.text)
            if title is not None:
                return title
            log.warning(
                "Модель не дала заголовок треда Leo",
                thread_id=str(task.thread_id),
                model=model,
                finish_reason=result.finish_reason,
            )
        return None

    async def compact(self, task: ThreadTask) -> None:
        """Fold the oldest unfolded messages into the thread's summary, portion by portion."""
        while await self._fold(task):
            continue

    async def _fold(self, task: ThreadTask) -> bool:
        """Fold one portion; whether there is another."""
        async with self._transactions.begin(task.scope(), read_only=True) as session:
            thread = await session.get(THREAD, task.thread_id)
            if thread is None:
                return False
            old = to_fold(await unfolded(session, thread))
            question = (await opening(session, thread))[:1]
            consent = await self._consent(session, task)
            summary, upto = thread.summary, thread.summary_upto
        if not old or not question or self._route is None:
            return False
        read = portion(old)
        token = boundary(secrets.token_bytes(BOUNDARY_BYTES))
        transcript = "\n\n".join([*([summary] if summary else []), *(line.told for line in read)])
        room = PORTION_TOKENS + SEGMENT_CAPS[Segment.SUMMARY]
        wrapped = wrap(clip(transcript, room), Label.of(Provenance.MEMORY), token)
        result = await self._ask(
            (task, f"compaction:{task.thread_id}:{read[-1].message_id}"),
            (SUMMARY_TASK, wrapped),
            (SUMMARY_TOKENS, consent),
            ModelCall(self._route),
        )
        if result is None:
            return False
        if not result.text.strip() or result.finish_reason in {REFUSED_FINISH, LENGTH_FINISH}:
            log.warning(
                "Модель не дала целой сводки треда Leo: прежняя остаётся",
                thread_id=str(task.thread_id),
                finish_reason=result.finish_reason,
            )
            return False
        head = FIRST_QUESTION.format(question=clip(question[0].text, FIRST_TOKENS))
        folded = clip(f"{head}\n\n{result.text.strip()}", SEGMENT_CAPS[Segment.SUMMARY])
        async with self._transactions.begin(task.scope()) as session:
            unchanged = (
                THREAD.summary_upto.is_(None) if upto is None else THREAD.summary_upto == upto
            )
            written = await session.execute(
                update(THREAD)
                .where(THREAD.id == task.thread_id, unchanged)
                .values(summary=folded, summary_upto=read[-1].message_id)
            )
        return len(read) < len(old) and cast("CursorResult[Any]", written).rowcount == 1

    async def _consent(self, session: AsyncSession, task: ThreadTask) -> bool:
        if task.user_id is None:
            return False
        return await self._ports.get(CONSENT_READER).cross_border(session, task.user_id)

    async def _ask(
        self,
        keyed: tuple[ThreadTask, str],
        prompt: tuple[str, str],
        limits: tuple[int, bool],
        call: ModelCall,
        *,
        reasoning: ReasoningEffort | None = None,
    ) -> ChatResult | None:
        """The model's answer, or None when it failed (logged). The call's key names
        its effect — a thread's title, a fold up to a message — so a repeat is recorded once."""
        task, effect = keyed
        instruction, content = prompt
        output, consent = limits
        if task.user_id is None:
            return None
        purpose = effect.split(":", 1)[0]
        scope, platform = payer_of(task.scope())
        context = CallContext(
            effect_key=f"agent.{effect}",
            feature=f"agent.{purpose}",
            call_class=call.call_class,
            origin=CallOrigin.BACKGROUND,
            scope=scope,
            platform_account=platform,
            cross_border_consent=consent,
        )
        request = ChatRequest(
            messages=(
                ChatMessage(role=Role.SYSTEM, parts=(TextPart(instruction),)),
                ChatMessage(role=Role.USER, parts=(TextPart(content),)),
            ),
            max_output_tokens=output,
            reasoning=reasoning,
        )
        try:
            return await self._ai.chat(context, call.route, request)
        except AiCallError as error:
            log.warning("Модель не помогла треду Leo", purpose=purpose, failure=error.failure.value)
            return None
