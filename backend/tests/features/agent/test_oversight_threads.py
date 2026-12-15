"""The administrator's Leo reads a person's conversations with Leo, audited (ADR 0098 LO-D6).

The operator lists a person's threads and reads one: the questions and answers come back in
order — the tool rounds do not — and each read leaves its row in the admin's audit log, in the
person's transaction. A thread of another person reads as missing and leaves no row; a thread
waiting for its erasure is gone; a person is refused both reads.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import PLATFORM_OPERATOR_ID
from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.oversight_threads import OversightThreads
from gorbusha.features.agent.channels.oversight_tools import (
    PersonThreadsIn,
    ThreadIn,
    oversight_tools,
)
from gorbusha.features.agent.infrastructure.thread_records import (
    AgentMessageRecord,
    AgentThreadRecord,
)
from gorbusha.features.identity.contracts import OPERATOR_AUDIT, OperatorAction, OperatorAudit
from tests.harness.database_access import DatabaseAccess

NOW = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


@dataclass
class Journal:
    """The admin's audit log as the slice writes to it."""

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


def context_of(user: uuid.UUID) -> ToolContext:
    return ToolContext(TenancyScope(user), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30))


def reads(db: DatabaseAccess, journal: Journal) -> tuple[ReadTool[Any, Any], ...]:
    ports = PortDirectory()
    ports.install([OPERATOR_AUDIT.bind(cast("OperatorAudit", journal))])
    bound = oversight_tools(OversightThreads(db.transactions, ports))
    return tuple(tool for tool in bound if isinstance(tool, ReadTool))


async def thread_of(db: DatabaseAccess, person: uuid.UUID, *, erased: bool = False) -> uuid.UUID:
    """A personal thread: a question, a tool round and an answer."""
    thread = uuid.uuid4()
    rows = (
        ("user", None, "Сколько я потратил?"),
        ("tool", None, "{}"),
        ("assistant", "done", "12 000 ₽"),
    )
    async with db.transactions.begin(TenancyScope(person)) as session:
        session.add(
            AgentThreadRecord(
                id=thread, user_id=person, scope_kind="personal", title="Расходы",
                last_activity_at=NOW, erase_after=NOW + timedelta(days=1) if erased else None,
            )
        )  # fmt: skip
        await session.flush()
        for index, (role, status, text) in enumerate(rows):
            session.add(
                AgentMessageRecord(
                    id=uuid.uuid4(), created_at=NOW + timedelta(seconds=index), thread_id=thread,
                    user_id=person, role=role, status=status, text=text,
                    tool_call_id="call-1" if role == "tool" else None,
                    tool_name="account.spend" if role == "tool" else None,
                )
            )  # fmt: skip
    return thread


async def test_the_operator_reads_a_person_s_thread_and_each_read_is_audited(
    db: DatabaseAccess,
) -> None:
    person = uuid.uuid4()
    thread = await thread_of(db, person)
    await thread_of(db, person, erased=True)
    journal = Journal()
    listing, reading = reads(db, journal)
    operator = context_of(PLATFORM_OPERATOR_ID)

    listed = await listing.run(PersonThreadsIn(person_id=person), operator)
    read = await reading.run(ThreadIn(person_id=person, thread_id=thread), operator)

    assert listed.output is not None
    assert [(t.id, t.title, t.messages) for t in listed.output.threads] == [(thread, "Расходы", 2)]
    assert read.output is not None
    assert [(m.role, m.text) for m in read.output.messages] == [
        ("user", "Сколько я потратил?"),
        ("assistant", "12 000 ₽"),
    ]
    assert journal.rows == [
        (person, OperatorAction.LEO_THREADS_LISTED, None),
        (person, OperatorAction.LEO_THREAD_READ, thread),
    ]


async def test_another_person_s_thread_is_missing_and_a_person_is_refused(
    db: DatabaseAccess,
) -> None:
    person, stranger = uuid.uuid4(), uuid.uuid4()
    thread = await thread_of(db, person)
    journal = Journal()
    _, reading = reads(db, journal)

    missing = await reading.run(
        ThreadIn(person_id=stranger, thread_id=thread), context_of(PLATFORM_OPERATOR_ID)
    )
    refused = await reading.run(ThreadIn(person_id=person, thread_id=thread), context_of(person))

    assert missing.error is not None
    assert missing.error.code is ToolErrorCode.NOT_FOUND
    assert refused.error is not None
    assert refused.error.code is ToolErrorCode.FORBIDDEN
    assert journal.rows == []
