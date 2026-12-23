"""A thread's messages as lines of conversation, for its title and its summary (Leo §7.3)."""

from typing import Any, Final
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.agent.application.history_text import server_note
from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.agent.domain.folding import SPEAKERS, Line
from gorbusha.features.agent.domain.threads import AnswerStatus, MessageRole
from gorbusha.features.agent.infrastructure.thread_records import (
    SPOKEN,
    AgentMessageRecord,
    AgentThreadRecord,
)

MESSAGE = AgentMessageRecord
SAID_BY: Final = (MessageRole.USER.value, MessageRole.ASSISTANT.value)


async def opening(session: AsyncSession, thread: AgentThreadRecord) -> list[Line]:
    """The thread's first question and its first answer."""
    rows = (
        await session.execute(
            select(MESSAGE.id, MESSAGE.role, MESSAGE.text, MESSAGE.tokens)
            .where(
                MESSAGE.thread_id == thread.id,
                MESSAGE.created_at >= thread.created_at,
                MESSAGE.role.in_(SAID_BY),
                SPOKEN,
            )
            .order_by(MESSAGE.created_at, MESSAGE.id)
            .limit(2)
        )
    ).all()
    return [Line(*row) for row in rows]


async def unfolded(session: AsyncSession, thread: AgentThreadRecord) -> list[Line]:
    """The messages the summary has not folded, oldest first, without failed answers."""
    since = thread.created_at
    if thread.summary_upto is not None:
        folded = await session.scalar(
            select(MESSAGE.created_at).where(
                MESSAGE.id == thread.summary_upto, MESSAGE.thread_id == thread.id
            )
        )
        since = folded or since
    conditions = [
        MESSAGE.thread_id == thread.id,
        MESSAGE.created_at >= since,
        MESSAGE.role.in_(tuple(SPEAKERS)),
        or_(MESSAGE.status.is_(None), MESSAGE.status != AnswerStatus.FAILED.value),
        SPOKEN,
    ]
    if thread.summary_upto is not None:
        conditions.append(MESSAGE.id != thread.summary_upto)
    rows = await session.execute(
        select(MESSAGE.id, MESSAGE.role, MESSAGE.text, MESSAGE.tokens, MESSAGE.digest)
        .where(*conditions)
        .order_by(MESSAGE.created_at, MESSAGE.id)
    )
    return [_line(*row) for row in rows]


def _line(
    message_id: UUID, role: str, text: str, tokens: int, digest: dict[str, Any] | None
) -> Line:
    """A message as a line; a card's decision is the server's note, kept in its digest."""
    if role != MessageRole.SERVER.value:
        return Line(message_id, role, text, tokens)
    note = server_note(digest)
    return Line(message_id, role, note, estimate_tokens(note))
