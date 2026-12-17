"""The engineer's failure inbox lists content-free signals and shows an audited run trace."""

import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import cast

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.composition.agent_cli import agent_failures_command
from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.entrypoints.cli import build_parser
from gorbusha.features.agent.application.failure_reads import FailureReads
from gorbusha.features.agent.infrastructure.run_records import AgentRunRecord
from gorbusha.features.agent.infrastructure.thread_records import (
    AgentMessageRecord,
    AgentThreadRecord,
)
from gorbusha.features.identity.contracts import OPERATOR_AUDIT, OperatorAction, OperatorAudit
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot

NOW = datetime.now(UTC)
QUESTION = "Закупки снова у Тихой Гавани"
ANSWER = "Сервис заказов не отвечает."


@dataclass
class Journal:
    """The admin's audit log as the test sees it."""

    rows: list[tuple[uuid.UUID, OperatorAction, uuid.UUID | None]] = field(default_factory=list)

    async def acted(
        self,
        session: AsyncSession,
        target: AccountRef,
        action: OperatorAction,
        subject_id: uuid.UUID | None = None,
    ) -> None:
        del session
        self.rows.append((target.user_id, action, subject_id))


@asynccontextmanager
async def opening(run_slot: RunSlot, journal: Journal) -> AsyncIterator[FailureReads]:
    shape = ProcessShape(role=ProcessRole.WORKERS)
    async with open_database_access(slot_url(run_slot), shape) as workers:
        ports = PortDirectory()
        ports.install([OPERATOR_AUDIT.bind(cast("OperatorAudit", journal))])
        yield FailureReads(workers.transactions, ports)


def run_record(
    person: uuid.UUID, thread: uuid.UUID, at: datetime, **fields: object
) -> AgentRunRecord:
    defaults: dict[str, object] = {
        "channel": "web",
        "language": "ru",
        "status": "completed",
        "outcome_code": "answered",
        "model": "probe/leo",
        "tier": "standard",
        "rounds": 2,
        "tool_calls": 1,
        "duration_ms": 1_000,
        "ended_at": at + timedelta(seconds=1),
        "determinism": {"tool_sequence": ["notes.search"]},
    }
    return AgentRunRecord(
        id=uuid.uuid4(), started_at=at, thread_id=thread, user_id=person,
        **(defaults | fields),
    )  # fmt: skip


def message(
    person: uuid.UUID, thread: uuid.UUID, run: uuid.UUID, at: datetime, **fields: object
) -> AgentMessageRecord:
    defaults: dict[str, object] = {"role": "assistant", "text": "", "status": "done"}
    return AgentMessageRecord(
        id=uuid.uuid4(), created_at=at, thread_id=thread, user_id=person, run_id=run,
        **(defaults | fields),
    )  # fmt: skip


async def seeded(db: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID, AgentRunRecord]:
    person, thread = uuid.uuid4(), uuid.uuid4()
    failed_at = NOW - timedelta(hours=2)
    runaway_at = NOW - timedelta(hours=1)
    normal = run_record(person, thread, NOW - timedelta(hours=3))
    failed = run_record(
        person, thread, failed_at, status="failed", outcome_code="turn_deadline",
        duration_ms=200_000, determinism={"tool_sequence": ["orders.list"]},
    )  # fmt: skip
    runaway = run_record(
        person, thread, runaway_at, rounds=44, tool_calls=12, duration_ms=344_000,
        determinism={"tool_sequence": ["orders.plan_purchase"] * 10 + ["orders.list"] * 3},
    )  # fmt: skip
    messages = [
        message(person, thread, runaway.id, runaway_at, role="user", status=None, text=QUESTION),
        message(
            person,
            thread,
            runaway.id,
            runaway_at + timedelta(seconds=1),
            tool_calls=[{"id": "c1", "name": "orders__plan_purchase", "arguments": {}}],
        ),
        message(
            person,
            thread,
            runaway.id,
            runaway_at + timedelta(seconds=2),
            role="tool",
            status=None,
            tool_name="orders.plan_purchase",
            tool_call_id="c1",
            digest={"text": "timeout"},
        ),
        message(
            person,
            thread,
            runaway.id,
            runaway_at + timedelta(seconds=3),
            text=ANSWER,
            steps=[{"id": "step-1", "activity": "orders.plan_purchase"}],
        ),
    ]
    async with db.transactions.begin(TenancyScope(person)) as session:
        session.add(
            AgentThreadRecord(id=thread, user_id=person, scope_kind="personal", title="Закупка")
        )
        await session.flush()
        session.add_all([normal, failed, runaway, *messages])
    return person, thread, runaway


async def test_failures_list_signals_without_text_and_show_an_audited_trace(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    person, thread, runaway = await seeded(db)
    journal = Journal()
    async with opening(run_slot, journal) as reads:
        rows = await reads.newest(days=7, limit=10)
        trace = await reads.show(runaway.id)
        missing = await reads.show(uuid.uuid4())

    assert [row.run_id for row in rows] == [runaway.id, rows[1].run_id]
    assert rows[0].signals == (
        "many_rounds:44", "many_calls:12", "long:344s",
        "repeat:orders.plan_purchase:10", "repeat:orders.list:3",
    )  # fmt: skip
    assert rows[1].signals == ("failed:turn_deadline", "long:200s")
    listed = json.dumps([row.listed() for row in rows], ensure_ascii=False)
    assert QUESTION not in listed
    assert ANSWER not in listed
    assert str(person) not in listed
    assert trace is not None
    messages = cast("list[dict[str, object]]", trace["messages"])
    assert messages[0]["text"] == QUESTION
    assert messages[1]["tool_calls"] == [
        {"id": "c1", "name": "orders__plan_purchase", "arguments": {}}
    ]
    assert messages[2]["digest"] == {"text": "timeout"}
    assert messages[3]["text"] == ANSWER
    assert missing is None
    assert journal.rows == [(person, OperatorAction.LEO_THREAD_READ, thread)]


def test_the_failures_parser_reads_the_window_and_the_run_id() -> None:
    parser = build_parser()
    listed = agent_failures_command(
        parser.parse_args(["agent", "failures", "list", "--days", "14", "--limit", "10"])
    )
    run_id = "0190a3f2-0000-7000-8000-000000000001"
    shown = agent_failures_command(parser.parse_args(["agent", "failures", "show", run_id]))

    assert (listed.action, listed.days, listed.limit, listed.run_id) == ("list", 14, 10, None)
    assert (shown.action, str(shown.run_id)) == ("show", run_id)
