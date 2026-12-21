"""Putting an answered clarifying question into its tool row before the run resumes."""

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.agent.domain.clarifications import ClarificationStatus
from gorbusha.features.agent.domain.digests import compact
from gorbusha.features.agent.domain.threads import MessageRole
from gorbusha.features.agent.infrastructure.clarification_records import AgentClarificationRecord
from gorbusha.features.agent.infrastructure.thread_records import AgentMessageRecord

CLARIFICATION = AgentClarificationRecord
MESSAGE = AgentMessageRecord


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
