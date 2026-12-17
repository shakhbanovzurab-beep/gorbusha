"""Durable progress of a run between worker segments (Leo §5.3, §11.1).

The row is created with the run's admission, claimed by one worker segment at a time with a
conditional update, rewritten only by that segment and deleted when the run ends or pauses.
A continuation task carries only the run and the segment it expects to follow; the terms,
the checkpoint and the resumed action come from the row.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.agent.application.run_checkpoint import Checkpoint
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.infrastructure.progress_records import AgentRunProgressRecord

PROGRESS = AgentRunProgressRecord
# Предел заметок в одном поле JSONB: ход хранит ссылки и метаданные, не разговор.
MAX_STATE_BYTES: Final = 2 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class ProgressClaim:
    """A segment's exclusive claim of a run and the state it continues from."""

    payload: TurnPayload
    segment: int
    resumed_action_id: UUID | None
    resumed_clarification_id: UUID | None
    checkpoint: Checkpoint


class RunProgressStore:
    """Creates, claims, saves and deletes runs' durable progress rows."""

    def __init__(
        self,
        transactions: Transactions,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._clock = clock

    async def create_in_session(
        self,
        session: AsyncSession,
        payload: TurnPayload,
        *,
        segment: int = 0,
        resumed_action_id: UUID | None = None,
        resumed_clarification_id: UUID | None = None,
    ) -> None:
        """Insert the row in the caller's transaction (admission or a card's resume)."""
        session.add(
            PROGRESS(
                run_id=payload.run_id,
                user_id=payload.user_id,
                thread_id=payload.thread_id,
                started_at=payload.started_at,
                segment=segment,
                terms=payload.model_dump(mode="json"),
                checkpoint={},
                resumed_action_id=resumed_action_id,
                resumed_clarification_id=resumed_clarification_id,
                updated_at=self._now(),
            )
        )

    async def claim(
        self, run_id: UUID, user_id: UUID, expected_segment: int
    ) -> ProgressClaim | None:
        """Take the next segment if the row is still at `expected_segment`; None otherwise."""
        async with self._transactions.begin(TenancyScope(user_id)) as session:
            row = (
                await session.execute(
                    update(PROGRESS)
                    .where(
                        PROGRESS.run_id == run_id,
                        PROGRESS.user_id == user_id,
                        PROGRESS.segment == expected_segment,
                    )
                    .values(segment=PROGRESS.segment + 1, updated_at=self._now())
                    .returning(
                        PROGRESS.terms,
                        PROGRESS.checkpoint,
                        PROGRESS.resumed_action_id,
                        PROGRESS.resumed_clarification_id,
                        PROGRESS.segment,
                    )
                )
            ).one_or_none()
        if row is None:
            return None
        payload = TurnPayload.model_validate(row.terms)
        checkpoint = Checkpoint.model_validate(row.checkpoint or {})
        return ProgressClaim(
            payload,
            int(row.segment),
            row.resumed_action_id,
            row.resumed_clarification_id,
            checkpoint,
        )

    async def save(self, run_id: UUID, user_id: UUID, segment: int, checkpoint: Checkpoint) -> bool:
        """Rewrite the checkpoint if this segment still owns the row; whether it did."""
        dumped = checkpoint.model_dump(mode="json")
        _ensure_size(dumped)
        async with self._transactions.begin(TenancyScope(user_id)) as session:
            won = await session.scalar(
                update(PROGRESS)
                .where(
                    PROGRESS.run_id == run_id,
                    PROGRESS.user_id == user_id,
                    PROGRESS.segment == segment,
                )
                .values(checkpoint=dumped, updated_at=self._now())
                .returning(PROGRESS.run_id)
            )
        return won is not None

    async def delete_in_session(self, session: AsyncSession, run_id: UUID) -> None:
        """Delete the row in the caller's transaction (every recorded end)."""
        await session.execute(delete(PROGRESS).where(PROGRESS.run_id == run_id))

    def _now(self) -> datetime:
        return self._clock()


def _ensure_size(state: dict[str, JsonValue]) -> None:
    """A checkpoint is references and small metadata; a runaway state stops being saved."""
    size = len(json.dumps(state, ensure_ascii=False).encode())
    if size > MAX_STATE_BYTES:
        message = f"чекпойнт хода Leo больше предела ({size} байт)"
        raise ValueError(message)
