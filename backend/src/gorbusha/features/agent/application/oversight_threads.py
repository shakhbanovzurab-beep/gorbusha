"""People's conversations with Leo as the administrator's Leo reads them (ADR 0098 LO-D6).

The administrator sees every person's Leo threads and what was said in them, and every such read
leaves a row of the admin's audit log naming the person and the thread — never the text. The
read and its row share the person's own transaction: no thread is shown without its trace. A
thread waiting for its erasure is gone for the administrator as for the person. Only the
questions and Leo's answers are read: the tool rounds and the server's notes are the model's
context, not the conversation.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import func, select

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.domain.threads import MessageRole
from gorbusha.features.agent.infrastructure.thread_records import (
    AgentMessageRecord,
    AgentThreadRecord,
)
from gorbusha.features.identity.contracts import OPERATOR_AUDIT, OperatorAction

THREAD = AgentThreadRecord
MESSAGE = AgentMessageRecord
SAID: Final = (MessageRole.USER.value, MessageRole.ASSISTANT.value)


@dataclass(frozen=True, slots=True)
class ThreadFacts:
    """One thread of a person, without its words."""

    id: UUID
    title: str | None
    scope: str
    org_id: UUID | None
    last_activity_at: datetime
    messages: int


@dataclass(frozen=True, slots=True)
class SaidFacts:
    """One question or answer of a thread."""

    at: datetime
    role: str
    text: str


class OversightThreads:
    """Lists and reads a person's Leo threads, each read audited."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def threads(self, user_id: UUID, limit: int) -> list[ThreadFacts]:
        """The person's threads, latest activity first, at most `limit`."""
        said = (
            select(func.count())
            .where(MESSAGE.thread_id == THREAD.id, MESSAGE.role.in_(SAID))
            .scalar_subquery()
        )
        statement = (
            select(THREAD, said)
            .where(THREAD.user_id == user_id, THREAD.erase_after.is_(None))
            .order_by(THREAD.last_activity_at.desc(), THREAD.id.desc())
            .limit(limit)
        )
        async with self._transactions.begin(TenancyScope(user_id)) as session:
            rows = (await session.execute(statement)).all()
            await self._ports.get(OPERATOR_AUDIT).acted(
                session, AccountRef(user_id), OperatorAction.LEO_THREADS_LISTED
            )
        return [
            ThreadFacts(
                thread.id,
                thread.title,
                thread.scope_kind,
                thread.org_id,
                thread.last_activity_at,
                count,
            )
            for thread, count in rows
        ]

    async def said(self, user_id: UUID, thread_id: UUID, limit: int) -> list[SaidFacts] | None:
        """The last `limit` questions and answers of the person's thread, oldest first; None
        when the person has no such thread."""
        exists = select(THREAD.id).where(
            THREAD.id == thread_id, THREAD.user_id == user_id, THREAD.erase_after.is_(None)
        )
        statement = (
            select(MESSAGE.created_at, MESSAGE.role, MESSAGE.text)
            .where(MESSAGE.thread_id == thread_id, MESSAGE.role.in_(SAID))
            .order_by(MESSAGE.created_at.desc(), MESSAGE.id.desc())
            .limit(limit)
        )
        async with self._transactions.begin(TenancyScope(user_id)) as session:
            if await session.scalar(exists) is None:
                return None
            rows = (await session.execute(statement)).all()
            await self._ports.get(OPERATOR_AUDIT).acted(
                session, AccountRef(user_id), OperatorAction.LEO_THREAD_READ, thread_id
            )
        return [SaidFacts(at, role, text) for at, role, text in reversed(rows)]
