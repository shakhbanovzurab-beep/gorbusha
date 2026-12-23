"""The thread's newest messages a model reads again, for a text turn and a voice conversation.

Segment 6 of a text turn (Leo §7.3): the newest messages after the thread's summary and before
the question, oldest first, as many as fit the window — a failed answer's text left out, a
regenerated question's earlier answers too, earlier turns' tool rounds always, a decided card
as a server note in registered words. A voice conversation reads the same messages with no
question yet, so text and voice go on from the same conversation (Leo §2.2 L-1).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from sqlalchemy import or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.agent.application.history_text import said
from gorbusha.features.agent.domain.budgets import estimate_tokens, recent_window
from gorbusha.features.agent.domain.threads import AnswerStatus, MessageRole
from gorbusha.features.agent.infrastructure.thread_records import (
    SPOKEN,
    AgentMessageRecord,
    AgentThreadRecord,
)

MESSAGE = AgentMessageRecord
# Строк читается с запасом: окно режет их по токенам, редкий тред упрётся в это число раньше.
HISTORY_ROWS: Final = 60
WINDOW_ROLES: Final = frozenset(
    role.value for role in (MessageRole.USER, MessageRole.ASSISTANT, MessageRole.SERVER)
)


@dataclass(frozen=True, slots=True)
class Said:
    """One earlier message as the model reads it again: who said it and the text."""

    role: MessageRole
    text: str


async def recent_messages(
    session: AsyncSession,
    thread: AgentThreadRecord,
    window: tuple[int, Callable[[str], str]],
    before: AgentMessageRecord | None = None,
) -> list[Said]:
    """The newest messages after the summary — before `before` when it is named — that fit
    `window` (its tokens and the boundary of a wrapped text), oldest first."""
    cap, boundary_of = window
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
        MESSAGE.user_id == thread.user_id,
        MESSAGE.created_at >= since,
        MESSAGE.role.in_(tuple(WINDOW_ROLES)),
        or_(MESSAGE.status.is_(None), MESSAGE.status != AnswerStatus.FAILED.value),
        SPOKEN,
    ]
    if before is not None:
        position = tuple_(MESSAGE.created_at, MESSAGE.id)
        conditions.append(position < tuple_(before.created_at, before.id))
    if thread.summary_upto is not None:
        conditions.append(MESSAGE.id != thread.summary_upto)
    rows = (
        await session.execute(
            select(MESSAGE.role, MESSAGE.text, MESSAGE.tokens, MESSAGE.sources, MESSAGE.digest)
            .where(*conditions)
            .order_by(MESSAGE.created_at.desc(), MESSAGE.id.desc())
            .limit(HISTORY_ROWS)
        )
    ).all()
    texts = [said(row.role, row.text, row.digest, row.sources, boundary_of) for row in rows]
    sizes = [row.tokens + estimate_tokens(text) - estimate_tokens(row.text)
             for row, text in zip(rows, texts, strict=True)]  # fmt: skip
    kept = recent_window(sizes, cap)
    return [Said(MessageRole(rows[i].role), texts[i]) for i in reversed(range(kept))]
