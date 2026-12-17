"""Problematic runs of Leo for an engineer's review: a content-free list and an audited trace.

`newest` reads ended runs from `agent_runs` only — ids, statuses, outcome codes, numbers and
tool names — and selects those that failed, stopped without an answer, took many rounds or
calls, ran long, or repeated one tool. No question, answer, digest or person id is returned.
`show` reads one run's conversation and tool rounds in the person's own transaction and writes
a `leo_thread_read` row of the admin's audit log there before returning the trace.
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy import or_, select

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.domain.runs import RunStatus
from gorbusha.features.agent.infrastructure.run_records import AgentRunRecord
from gorbusha.features.agent.infrastructure.thread_records import (
    AgentMessageRecord,
    AgentThreadRecord,
)
from gorbusha.features.identity.contracts import OPERATOR_AUDIT, OperatorAction

RUN = AgentRunRecord
MESSAGE = AgentMessageRecord
THREAD = AgentThreadRecord
HIGH_ROUNDS: Final = 8
HIGH_CALLS: Final = 8
LONG_MS: Final = 120_000
REPEATED_CALLS: Final = 3
SCAN_FACTOR: Final = 4
SCAN_MAX: Final = 1_000


@dataclass(frozen=True, slots=True)
class FailureRun:
    """One problematic run as the content-free list keeps it."""

    run_id: UUID
    thread_id: UUID
    started_at: datetime
    ended_at: datetime | None
    status: str
    outcome: str | None
    model: str | None
    tier: str | None
    rounds: int
    tool_calls: int
    duration_ms: int | None
    repeated: tuple[tuple[str, int], ...]
    signals: tuple[str, ...]

    def listed(self) -> dict[str, object]:
        """The run as a JSON-ready line: ids, codes and numbers only."""
        return {
            "run_id": str(self.run_id),
            "thread_id": str(self.thread_id),
            "started_at": self.started_at.isoformat(),
            "ended_at": None if self.ended_at is None else self.ended_at.isoformat(),
            "status": self.status,
            "outcome": self.outcome,
            "model": self.model,
            "tier": self.tier,
            "rounds": self.rounds,
            "tool_calls": self.tool_calls,
            "duration_ms": self.duration_ms,
            "repeated": {tool: count for tool, count in self.repeated},
            "signals": list(self.signals),
        }


def _sequence(run: AgentRunRecord) -> list[str]:
    """The tool names the run called, in order, when they were recorded."""
    raw = (run.determinism or {}).get("tool_sequence")
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, str)]


def _signals(run: AgentRunRecord) -> tuple[tuple[str, ...], tuple[tuple[str, int], ...]]:
    """Why the run looks worth a look, and its repeated tools."""
    signals: list[str] = []
    if run.status == RunStatus.FAILED.value:
        signals.append(f"failed:{run.outcome_code or 'failed'}")
    elif run.status == RunStatus.CANCELLED.value:
        signals.append(f"cancelled:{run.outcome_code or 'cancelled'}")
    elif run.outcome_code and run.outcome_code != "answered":
        signals.append(f"outcome:{run.outcome_code}")
    if run.rounds >= HIGH_ROUNDS:
        signals.append(f"many_rounds:{run.rounds}")
    if run.tool_calls >= HIGH_CALLS:
        signals.append(f"many_calls:{run.tool_calls}")
    if run.duration_ms is not None and run.duration_ms >= LONG_MS:
        signals.append(f"long:{run.duration_ms // 1000}s")
    repeated = tuple(
        (tool, count)
        for tool, count in Counter(_sequence(run)).most_common()
        if count >= REPEATED_CALLS
    )
    signals.extend(f"repeat:{tool}:{count}" for tool, count in repeated)
    return tuple(signals), repeated


def _failure(
    run: AgentRunRecord,
    signals: tuple[str, ...],
    repeated: tuple[tuple[str, int], ...],
) -> FailureRun:
    return FailureRun(
        run.id,
        run.thread_id,
        run.started_at,
        run.ended_at,
        run.status,
        run.outcome_code,
        run.model,
        run.tier,
        run.rounds,
        run.tool_calls,
        run.duration_ms,
        repeated,
        signals,
    )


def _message(row: AgentMessageRecord) -> dict[str, object]:
    """One conversation or round row as the engineer's trace keeps it."""
    found: dict[str, object] = {
        "id": str(row.id),
        "role": row.role,
        "created_at": row.created_at.isoformat(),
        "text": row.text,
    }
    optional = {
        "status": row.status,
        "tool_calls": row.tool_calls,
        "tool_name": row.tool_name,
        "tool_call_id": row.tool_call_id,
        "digest": row.digest,
        "steps": row.steps or None,
        "sources": row.sources or None,
        "artifacts": row.artifacts or None,
        "attachments": row.attachments or None,
        "duration_ms": row.duration_ms,
    }
    found.update({key: value for key, value in optional.items() if value is not None})
    if row.action_ids:
        found["action_ids"] = [str(action) for action in row.action_ids]
    if row.result_id is not None:
        found["result_id"] = str(row.result_id)
    return found


class FailureReads:
    """Lists problematic runs by metadata and reads one run's trace, audited."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._clock = clock

    async def newest(self, days: int, limit: int) -> list[FailureRun]:
        """Ended runs with a failure or runaway signal, newest first; no text."""
        since = self._clock() - timedelta(days=days)
        candidates = min(max(limit * SCAN_FACTOR, limit), SCAN_MAX)
        interesting = or_(
            RUN.status != RunStatus.COMPLETED.value,
            RUN.outcome_code.is_(None),
            RUN.outcome_code != "answered",
            RUN.rounds >= HIGH_ROUNDS,
            RUN.tool_calls >= HIGH_CALLS,
            RUN.duration_ms >= LONG_MS,
        )
        statement = (
            select(RUN)
            .where(RUN.started_at >= since, RUN.ended_at.is_not(None), interesting)
            .order_by(RUN.started_at.desc(), RUN.id.desc())
            .limit(candidates)
        )
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            rows = list(await session.scalars(statement))
        found: list[FailureRun] = []
        for row in rows:
            signals, repeated = _signals(row)
            if not signals:
                continue
            found.append(_failure(row, signals, repeated))
            if len(found) >= limit:
                break
        return found

    async def show(self, run_id: UUID) -> dict[str, object] | None:
        """One run with its messages and tool rounds; its read leaves an audit row."""
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            located = await session.scalar(
                select(RUN)
                .where(RUN.id == run_id)
                .order_by(RUN.started_at.desc(), RUN.id.desc())
                .limit(1)
            )
        if located is None:
            return None
        user_id = located.user_id
        async with self._transactions.begin(TenancyScope(user_id)) as session:
            run = await session.scalar(
                select(RUN).where(
                    RUN.id == run_id,
                    RUN.user_id == user_id,
                    RUN.started_at == located.started_at,
                )
            )
            if run is None:
                return None
            thread = await session.scalar(
                select(THREAD).where(THREAD.id == run.thread_id, THREAD.user_id == user_id)
            )
            if thread is not None and thread.erase_after is not None:
                return None
            messages = list(
                await session.scalars(
                    select(MESSAGE)
                    .where(
                        MESSAGE.run_id == run.id,
                        MESSAGE.user_id == user_id,
                        MESSAGE.thread_id == run.thread_id,
                    )
                    .order_by(MESSAGE.created_at, MESSAGE.id)
                )
            )
            await self._ports.get(OPERATOR_AUDIT).acted(
                session, AccountRef(user_id), OperatorAction.LEO_THREAD_READ, run.thread_id
            )
        signals, repeated = _signals(run)
        return _failure(run, signals, repeated).listed() | {
            "language": run.language,
            "cost_micro_usd": run.cost_micro_usd,
            "ttft_ms": run.ttft_ms,
            "overhead_ms": run.overhead_ms,
            "routing": run.routing,
            "determinism": run.determinism,
            "thread_exists": thread is not None,
            "messages": [_message(row) for row in messages],
        }
