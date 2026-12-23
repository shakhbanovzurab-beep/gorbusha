"""What Leo recalls of the person for a turn, and the profile core (Leo §7.2, §7.3, step 4).

Recall first reads the person's current facts in Personal and the workspaces they are in now: a
memory that fits a turn whole is given whole, at once — the provider takes about half a second
to embed a question, and a person with nothing or little to recall never waits for it. A larger
one is searched: the question with the start of the previous answer is embedded once, and the
exact nearest 40 of the current model, through the b-tree on the person (MM-D6), above the
floor, are packed within the turn's budget. It never fails a turn: no consent, memory off,
nothing held, a late or failed call each answer nothing and are counted. The "has memories" bit
spares a person with no current fact even the read. The profile core is read in the agent's
own transaction: whether memory is on, then pinned facts and preferences in a fixed order.
"""

import asyncio
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.errors import AiCallError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.agent.contracts.memory import ProfileCore, RecalledFact, RecallRequest
from gorbusha.features.memory.application.fact_list import FactLists
from gorbusha.features.memory.application.fact_rows import FACT, fact_of, visible
from gorbusha.features.memory.application.switch import memory_on
from gorbusha.features.memory.domain.facts import Fact, FactKind, FactStatus
from gorbusha.features.memory.domain.packing import (
    RECALL_FACTS,
    RECALL_FLOOR,
    RECALL_POOL,
    Near,
    profile,
    recalled,
    whole,
)
from gorbusha.features.memory.domain.trust import label_of, taint_of
from gorbusha.features.memory.infrastructure.embeddings import Embedder, Payer
from gorbusha.features.memory.infrastructure.metrics import MemoryMetrics, RecallOutcome
from gorbusha.features.memory.infrastructure.presence import TTL_SECONDS, has_memories_key

EMPTY: Final = b"0"
# Столько закреплённых фактов и предпочтений профиль читает, прежде чем уложить их в бюджет.
PROFILE_ROWS: Final = 200
type Recalled = tuple[RecallOutcome, tuple[RecalledFact, ...]]


def recalled_fact(fact: Fact) -> RecalledFact:
    """The agent's view of a fact: its words, kind, label and the taint it brings."""
    return RecalledFact(fact.statement, fact.kind.value, label_of(fact.source), taint_of(fact))


def _given(facts: Sequence[Fact]) -> Recalled:
    """The facts a turn gets, and how the recall counts."""
    outcome = RecallOutcome.HIT if facts else RecallOutcome.EMPTY
    return outcome, tuple(recalled_fact(fact) for fact in facts)


class Recall:
    """The `agent.memory_recall` and `agent.profile_facts` bindings."""

    def __init__(
        self,
        transactions: Transactions,
        collaborators: tuple[FactLists, Embedder, Redis, MemoryMetrics],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._lists, self._embedder, self._valkey, self._metrics = collaborators
        self._clock = clock

    async def recall(self, request: RecallRequest) -> tuple[RecalledFact, ...]:
        """The facts that matter for the question; nothing, counted, when there are none."""
        started = time.monotonic()
        try:
            async with asyncio.timeout(request.deadline.total_seconds()):
                outcome, facts = await self._recall(request)
        except TimeoutError:
            outcome, facts = RecallOutcome.LATE, ()
        self._metrics.recalled(outcome, time.monotonic() - started, len(facts))
        return facts

    async def _recall(self, request: RecallRequest) -> Recalled:
        if not request.cross_border_consent:
            return RecallOutcome.NO_CONSENT, ()
        if await self._valkey.get(has_memories_key(request.user_id)) == EMPTY:
            return RecallOutcome.EMPTY, ()
        settled = await self._unsearched(request)
        if settled is not None:
            return settled
        payer = Payer(TenancyScope(request.user_id), request.cross_border_consent)
        try:
            vector = await self._embedder.question(
                payer, request.query, str(new_id()), request.deadline
            )
        except AiCallError:
            return RecallOutcome.FAILED, ()
        near = await self._nearest(request.user_id, vector)
        return _given(recalled(near, self._clock(), RECALL_FLOOR, request.max_tokens))

    async def _unsearched(self, request: RecallRequest) -> Recalled | None:
        """What needs no search: memory off, nothing held, or a memory small enough to give
        whole; None when the question must be embedded."""
        user_id = request.user_id
        async with self._transactions.begin(TenancyScope(user_id), read_only=True) as s:
            if not await memory_on(s, user_id):
                return RecallOutcome.OFF, ()
            spaces = await self._lists.spaces(s, user_id)
            rows = await s.scalars(
                select(FACT)
                .where(visible(user_id, spaces), FACT.status == FactStatus.ACTIVE.value)
                .where(FACT.valid_to.is_(None))
                .limit(RECALL_FACTS + 1)
            )
            facts = [fact_of(row) for row in rows]
            held = bool(facts) or await self._held(s, user_id)
        if not held:
            await self._valkey.set(has_memories_key(user_id), EMPTY, ex=TTL_SECONDS)
        small = whole(facts, self._clock(), request.max_tokens)
        return None if small is None else _given(small)

    async def _nearest(self, user_id: UUID, vector: Sequence[float]) -> list[Near]:
        """The nearest current facts; none once the person switched memory off meanwhile."""
        async with self._transactions.begin(TenancyScope(user_id), read_only=True) as s:
            if not await memory_on(s, user_id):
                return []
            spaces = await self._lists.spaces(s, user_id)
            distance = FACT.embedding.cosine_distance(vector)
            rows = (
                await s.execute(
                    select(FACT, distance)
                    .where(
                        visible(user_id, spaces),
                        FACT.status == FactStatus.ACTIVE.value,
                        FACT.embedding_model == self._embedder.model,
                    )
                    .order_by(distance)
                    .limit(RECALL_POOL)
                )
            ).all()
        return [Near(fact_of(row), 1 - float(gap)) for row, gap in rows]

    @staticmethod
    async def _held(session: AsyncSession, user_id: UUID) -> bool:
        """Whether the person holds any current fact, embedded or not yet."""
        found = await session.scalar(
            select(FACT.id)
            .where(FACT.user_id == user_id, FACT.status == FactStatus.ACTIVE.value)
            .where(FACT.valid_to.is_(None))
            .limit(1)
        )
        return found is not None

    async def enabled(self, session: AsyncSession, user_id: UUID) -> bool:
        """Whether the person's memory is on, in the agent's transaction."""
        return await memory_on(session, user_id)

    async def profile(self, session: AsyncSession, user_id: UUID, max_tokens: int) -> ProfileCore:
        """Pinned facts, then preferences, within the budget, in the agent's transaction."""
        if not await memory_on(session, user_id):
            return ProfileCore(enabled=False, facts=())
        spaces = await self._lists.spaces(session, user_id)
        rows = await session.scalars(
            select(FACT)
            .where(
                visible(user_id, spaces),
                FACT.status == FactStatus.ACTIVE.value,
                or_(FACT.pinned, FACT.kind == FactKind.PREFERENCE.value),
            )
            .order_by(FACT.pinned.desc(), FACT.last_confirmed_at.desc())
            .limit(PROFILE_ROWS)
        )
        chosen = profile([fact_of(row) for row in rows], self._clock(), max_tokens)
        return ProfileCore(enabled=True, facts=tuple(recalled_fact(fact) for fact in chosen))
