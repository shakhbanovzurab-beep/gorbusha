"""The thread's newest messages a model reads again, for a text turn and a voice conversation.

Segment 6 of a text turn (Leo §7.3): the newest messages after the thread's summary and before
the question, oldest first, as many as fit the window, the last question and its answer always,
shortened when they are longer than it — a failed answer's text left out, a regenerated
question's earlier answers too, earlier turns' tool rounds always, a decided card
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
from gorbusha.features.agent.domain.context import clip
from gorbusha.features.agent.domain.threads import AnswerStatus, MessageRole
from gorbusha.features.agent.infrastructure.thread_records import (
    SPOKEN,
    AgentMessageRecord,
    AgentThreadRecord,
)

MESSAGE = AgentMessageRecord
# Строк читается с запасом: окно режет их по токенам, редкий тред упрётся в это число раньше.
HISTORY_ROWS: Final = 60
# Обрывок короче этого ничего не говорит модели: окно остаётся без него.
LEAST_CUT: Final = 300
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
    texts, sizes = _with_last_exchange([row.role for row in rows], texts, sizes, cap)
    kept = recent_window(sizes, cap)
    return [Said(MessageRole(rows[i].role), texts[i]) for i in reversed(range(kept))]


def _with_last_exchange(
    roles: list[str], texts: list[str], sizes: list[int], cap: int
) -> tuple[list[str], list[int]]:
    """The newest messages with the last question and its answer sure to fit: the longest of
    them is shortened to the room the others leave, so "sort that table" has a table to sort."""
    last = next((i for i, role in enumerate(roles) if role == MessageRole.USER.value), None)
    if last is None or sum(sizes[: last + 1]) <= cap:
        return texts, sizes
    longest = max(range(last + 1), key=lambda i: sizes[i])
    room = cap - (sum(sizes[: last + 1]) - sizes[longest])
    if room < LEAST_CUT:
        return texts, sizes
    texts, sizes = list(texts), list(sizes)
    texts[longest] = clip(texts[longest], room)
    sizes[longest] = estimate_tokens(texts[longest])
    return texts, sizes
