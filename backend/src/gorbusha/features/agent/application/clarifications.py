"""Clarifying questions inside a run: ask, wait, answer and hand the run back for its next round."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Final, Protocol, cast
from uuid import UUID

import structlog
from pydantic import JsonValue
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.agent.application.question_request import QuestionRequest
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.agent.domain.clarifications import (
    ANSWER_MAX,
    CLARIFICATION_EXPIRY,
    OPTION_MAX,
    OPTIONS_MAX,
    OPTIONS_MIN,
    QUESTION_MAX,
    ClarificationStatus,
)
from gorbusha.features.agent.domain.digests import compact
from gorbusha.features.agent.domain.runs import RunStatus
from gorbusha.features.agent.domain.threads import MessageRole
from gorbusha.features.agent.infrastructure.clarification_records import AgentClarificationRecord
from gorbusha.features.agent.infrastructure.run_records import AgentRunRecord
from gorbusha.features.agent.infrastructure.thread_records import AgentMessageRecord
from gorbusha.features.identity.contracts import Principal

CLARIFICATION = AgentClarificationRecord
MESSAGE = AgentMessageRecord
log = structlog.stdlib.get_logger(__name__)


class ClarificationPayload(ScopedTaskPayload):
    """A paused run whose clarifying question was answered."""

    run_id: UUID
    thread_id: UUID
    clarification_id: UUID


RESUME_CLARIFICATION: Final = TaskDeclaration(
    name="agent.resume_clarification",
    queue=TaskQueue.AGENT,
    payload=ClarificationPayload,
    deadline=timedelta(seconds=200),
    retry=NO_RETRY,
)


class ClarificationQueue(Protocol):
    """Hands an answered run to the `agent` queue for its next round."""

    async def send(
        self, task: TaskDeclaration[ClarificationPayload], payload: ClarificationPayload
    ) -> str:
        """Queue the resume; its task id."""
        ...


def not_found() -> AppError:
    """No clarification of the person by that id."""
    return AppError("clarification_not_found", HTTPStatus.NOT_FOUND)


def not_pending() -> AppError:
    """The question no longer waits for an answer."""
    return AppError("clarification_not_pending", HTTPStatus.CONFLICT)


def invalid_answer() -> AppError:
    """The answer does not fit the question or its options."""
    return AppError("clarification_answer_invalid", HTTPStatus.UNPROCESSABLE_CONTENT)


def card_of(record: AgentClarificationRecord) -> dict[str, JsonValue]:
    """The clarification as the stream and API show it."""
    return {
        "id": str(record.id),
        "run_id": str(record.run_id),
        "thread_id": str(record.thread_id),
        "question": record.question,
        "options": list(record.options),
        "allow_free_text": record.allow_free_text,
        "status": record.status,
        "answer": record.answer,
        "created_at": record.created_at.isoformat(),
        "expires_at": record.expires_at.isoformat(),
        "answered_at": None if record.answered_at is None else record.answered_at.isoformat(),
    }


class Clarifications:
    """Asks clarifying questions and takes the person's answer."""

    def __init__(
        self,
        transactions: Transactions,
        queue: ClarificationQueue | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._queue = queue
        self._clock = clock

    async def ask(self, request: QuestionRequest) -> AgentClarificationRecord:
        """Store one pending question for the run; the run pauses on it."""
        payload = request.payload
        clean_question = request.question.strip()
        clean_options = [option.strip() for option in request.options]
        valid = (
            1 <= len(clean_question) <= QUESTION_MAX
            and OPTIONS_MIN <= len(clean_options) <= OPTIONS_MAX
            and all(1 <= len(option) <= OPTION_MAX for option in clean_options)
            and len(set(clean_options)) == len(clean_options)
        )
        if not valid:
            message = "некорректный уточняющий вопрос"
            raise ValueError(message)
        user_id = payload.scope().user_id
        if user_id is None:
            message = "уточняющий вопрос без человека"
            raise ValueError(message)
        now = self._clock()
        record = CLARIFICATION(
            id=new_id(), user_id=user_id, thread_id=payload.thread_id, run_id=payload.run_id,
            call_id=request.call_id, question=clean_question, options=clean_options,
            allow_free_text=request.allow_free_text,
            status=ClarificationStatus.PROPOSED.value, taint=int(request.taint),
            taint_sources=list(request.taint_sources),
            expires_at=now + CLARIFICATION_EXPIRY, created_at=now, updated_at=now,
        )  # fmt: skip
        async with self._transactions.begin(payload.scope()) as session:
            existing = await session.scalar(
                select(CLARIFICATION)
                .where(
                    CLARIFICATION.run_id == payload.run_id,
                    CLARIFICATION.user_id == user_id,
                    CLARIFICATION.call_id == request.call_id,
                )
                .order_by(CLARIFICATION.created_at.desc(), CLARIFICATION.id.desc())
                .limit(1)
            )
            if existing is not None:
                return existing
            session.add(record)
        return record

    async def answer(
        self, principal: Principal, clarification_id: UUID, answer: str
    ) -> AgentClarificationRecord:
        """Record the person's answer once and hand the paused run back to the queue."""
        clean = answer.strip()
        if not 1 <= len(clean) <= ANSWER_MAX:
            raise invalid_answer()
        now = self._clock()
        async with self._transactions.begin(principal.scope()) as session:
            record = await session.scalar(
                select(CLARIFICATION).where(
                    CLARIFICATION.id == clarification_id,
                    CLARIFICATION.user_id == principal.user_id,
                )
            )
            if record is None:
                raise not_found()
            if record.status != ClarificationStatus.PROPOSED.value or record.expires_at <= now:
                raise not_pending()
            if not record.allow_free_text and clean not in record.options:
                raise invalid_answer()
            run_status = await session.scalar(
                select(AgentRunRecord.status).where(
                    AgentRunRecord.id == record.run_id,
                    AgentRunRecord.user_id == principal.user_id,
                )
            )
            if run_status != RunStatus.PAUSED.value:
                raise not_pending()
            updated = await session.scalar(
                update(CLARIFICATION)
                .where(
                    CLARIFICATION.id == clarification_id,
                    CLARIFICATION.user_id == principal.user_id,
                    CLARIFICATION.status == ClarificationStatus.PROPOSED.value,
                    CLARIFICATION.expires_at > now,
                )
                .values(
                    status=ClarificationStatus.ANSWERED.value,
                    answer=clean,
                    answered_at=now,
                    updated_at=now,
                )
                .returning(CLARIFICATION)
            )
            if updated is None:
                raise not_pending()
            record = cast(AgentClarificationRecord, updated)
        await self._send(principal.user_id, record)
        return record

    async def _send(self, user_id: UUID, record: AgentClarificationRecord) -> None:
        if self._queue is None:
            return
        payload = ClarificationPayload(
            user_id=user_id, run_id=record.run_id, thread_id=record.thread_id,
            clarification_id=record.id,
        )  # fmt: skip
        try:
            await self._queue.send(RESUME_CLARIFICATION, payload)
        except (*REDIS_FAILURES, TaskQueueUnavailableError) as error:
            log.warning("Отвеченный вопрос Leo не передан воркеру", error_type=type(error).__name__)

    async def get(self, principal: Principal, clarification_id: UUID) -> AgentClarificationRecord:
        """One of the person's clarifications."""
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            record = await session.scalar(
                select(CLARIFICATION).where(
                    CLARIFICATION.id == clarification_id,
                    CLARIFICATION.user_id == principal.user_id,
                )
            )
        if record is None:
            raise not_found()
        return record


async def fold_answer(
    session: AsyncSession, payload: TurnPayload, clarification_id: UUID
) -> AgentClarificationRecord:
    """Put the person's answer where the ask_user call's waiting result stood."""
    record = await session.scalar(
        select(CLARIFICATION).where(
            CLARIFICATION.id == clarification_id,
            CLARIFICATION.user_id == payload.user_id,
            CLARIFICATION.run_id == payload.run_id,
        )
    )
    if record is None or record.status != ClarificationStatus.ANSWERED.value:
        message = "ответ на уточняющий вопрос не найден"
        raise ValueError(message)
    text = compact({"answer": record.answer or ""})
    await session.execute(
        update(MESSAGE)
        .where(
            MESSAGE.run_id == payload.run_id,
            MESSAGE.user_id == payload.user_id,
            MESSAGE.role == MessageRole.TOOL.value,
            MESSAGE.tool_call_id == record.call_id,
        )
        .values(digest={"text": text}, tokens=estimate_tokens(text))
    )
    return record


async def pending_for_run(
    session: AsyncSession, run_id: UUID, user_id: UUID
) -> AgentClarificationRecord | None:
    """The question a paused run still waits on, if any."""
    return await session.scalar(
        select(CLARIFICATION).where(
            CLARIFICATION.run_id == run_id,
            CLARIFICATION.user_id == user_id,
            CLARIFICATION.status == ClarificationStatus.PROPOSED.value,
        )
    )
