"""Round rows and the checkpoint commit together, and the conversation read back (Leo §5.3).

Each completed tool round is written as `agent_messages` rows — the model's message and the
answer to each call — in the same transaction that clears the pending round in the run's
progress row. A crash therefore leaves either both or neither, and a resumed run never
duplicates a round or loses one. The conversation's authoritative content is always these
rows, never a checkpoint.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.requests import ChatMessage
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.agent.application.run_checkpoint import Checkpoint
from gorbusha.features.agent.application.run_earlier import read_again
from gorbusha.features.agent.application.run_work import Round, RunWork
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.agent.domain.threads import AnswerStatus, MessageRole
from gorbusha.features.agent.infrastructure.progress_records import AgentRunProgressRecord
from gorbusha.features.agent.infrastructure.thread_records import AgentMessageRecord

MESSAGE = AgentMessageRecord
PROGRESS = AgentRunProgressRecord
TICK: Final = timedelta(microseconds=1)
MESSAGE_ROLES: Final = (
    MessageRole.ASSISTANT.value,
    MessageRole.TOOL.value,
    MessageRole.SERVER.value,
)


def round_rows(
    payload: TurnPayload, work: RunWork, data: Round
) -> tuple[list[AgentMessageRecord], datetime]:
    """The rows of one round, strictly after the previous row and in their model order."""
    floor = max(payload.started_at, work.last_row_at or payload.started_at)
    moment = max(data.at.astimezone(UTC), floor + TICK)
    rows: list[AgentMessageRecord] = []
    calls = [{"id": call.call_id, "name": call.name, "arguments": call.arguments}
             for call in data.calls]  # fmt: skip
    rows.append(
        MESSAGE(
            id=new_id(), created_at=moment, thread_id=payload.thread_id,
            user_id=payload.user_id, run_id=payload.run_id,
            role=MessageRole.ASSISTANT.value, status=AnswerStatus.DONE.value,
            text=data.text, tool_calls=calls, tokens=estimate_tokens(data.text),
        )
    )  # fmt: skip
    for answer in data.answers:
        moment += TICK
        rows.append(
            MESSAGE(
                id=new_id(), created_at=moment, thread_id=payload.thread_id,
                user_id=payload.user_id, run_id=payload.run_id,
                role=MessageRole.TOOL.value, tool_call_id=answer.call_id,
                tool_name=answer.tool,
                digest={"text": answer.content}, result_id=answer.result_id,
                tokens=estimate_tokens(answer.content),
            )
        )  # fmt: skip
    return rows, moment


async def save_round(  # noqa: PLR0913 — строка раунда и её чекпойнт одной транзакцией
    transactions: Transactions,
    payload: TurnPayload,
    data: Round,
    work: RunWork,
    checkpoint: Callable[[], Checkpoint],
    *,
    segment: int,
) -> bool:
    """Write a round's rows and the cleared-pending checkpoint in one transaction.

    False when this segment no longer owns the run: nothing is written then.
    """
    rows, last = round_rows(payload, work, data)
    work.last_row_at = last
    state = checkpoint()
    dumped = state.model_dump(mode="json")
    now = datetime.now(UTC)
    async with transactions.begin(payload.scope()) as session:
        won = await session.scalar(
            update(PROGRESS)
            .where(
                PROGRESS.run_id == payload.run_id,
                PROGRESS.user_id == payload.user_id,
                PROGRESS.segment == segment,
            )
            .values(checkpoint=dumped, updated_at=now)
            .returning(PROGRESS.run_id)
        )
        if won is None:
            return False
        session.add_all(rows)
    return True


async def saved_messages(session: AsyncSession, payload: TurnPayload) -> tuple[ChatMessage, ...]:
    """The run's own past rows as the model reads them again, oldest first."""
    rows = list(
        await session.scalars(
            select(MESSAGE)
            .where(
                MESSAGE.thread_id == payload.thread_id,
                MESSAGE.user_id == payload.user_id,
                MESSAGE.run_id == payload.run_id,
                MESSAGE.role.in_(MESSAGE_ROLES),
            )
            .order_by(MESSAGE.created_at, MESSAGE.id)
        )
    )
    return tuple(
        message for row in rows if row.id != payload.reply_id and (message := read_again(row))
    )
