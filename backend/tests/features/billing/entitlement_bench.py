"""Subscriptions and cached entitlements over the slot's database and Valkey.

Builds on the catalogue bench (the plan table is restored after each test) and adds the
ledger, the snapshots with a settable clock and a way to take the databases away.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID

import pytest_asyncio
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.billing.application.entitlement_snapshots import EntitlementSnapshots
from gorbusha.features.billing.application.subscription_ledger import (
    PlanRef,
    SubscriptionLedger,
    SubscriptionTerms,
)
from gorbusha.features.billing.domain.plans import BillingPeriod
from gorbusha.features.billing.infrastructure.entitlement_cache import EntitlementCache
from gorbusha.features.billing.module import BILLING
from tests.features.billing.catalogue_bench import CatalogueBench
from tests.harness.database_access import DatabaseAccess


class HomesUnreachable:
    """Transactions of a database out of reach: the database refuses."""

    def begin(self, scope: TenancyScope, *, read_only: bool = False) -> object:
        """Refuse as an outage would."""
        del read_only
        raise DatabaseUnavailableError()


@dataclass
class Clock:
    """A clock the test moves; it starts at the real time, as the composed app's clock does."""

    now: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __call__(self) -> datetime:
        return self.now

    def advance(self, by: timedelta) -> None:
        """Move time forward."""
        self.now += by


@dataclass(frozen=True, slots=True)
class EntitlementBench:
    """The ledger, the snapshots, their cache and the catalogue bench underneath."""

    db: DatabaseAccess
    catalogue: CatalogueBench
    cache: EntitlementCache
    ledger: SubscriptionLedger
    effects: EffectLedger
    snapshots: EntitlementSnapshots
    ledger_outbox: EventOutbox
    clock: Clock = field(default_factory=Clock)

    def without_database(self) -> EntitlementSnapshots:
        """Snapshots over the same cache with no database to read."""
        return EntitlementSnapshots(self.unreachable(), self.cache, self.clock)

    @staticmethod
    def unreachable() -> Transactions:
        """Transactions whose the database is out of reach."""
        return cast("Transactions", HomesUnreachable())

    async def subscribe(
        self,
        owner: UUID,
        plan: tuple[str, str],
        lasting: timedelta = timedelta(days=30),
        queued: tuple[tuple[UUID, int], ...] = (),
    ) -> int:
        """Record a monthly subscription to the plan `(id, slug)` in a committed transaction."""
        user_id = owner
        state = SubscriptionTerms(
            PlanRef(UUID(plan[0]), plan[1]),
            billing_period=BillingPeriod.MONTH,
            started_at=self.clock.now - timedelta(days=1),
            expires_at=self.clock.now + lasting,
            queued=queued,
        )
        scope = TenancyScope(user_id)
        async with self.db.transactions.begin(scope) as session:
            return await self.ledger.record(session, user_id, state)


@pytest_asyncio.fixture
async def entitlements(
    catalogue: CatalogueBench, db: DatabaseAccess, valkey: Redis
) -> AsyncIterator[EntitlementBench]:
    """The bench over the slot's database and Valkey."""
    cache = EntitlementCache(valkey)
    outbox = EventOutbox(EventTypes(BILLING.events))
    clock = Clock()
    yield EntitlementBench(
        db=db,
        catalogue=catalogue,
        cache=cache,
        ledger=SubscriptionLedger(outbox, cache),
        effects=EffectLedger(EffectKeyMetrics(CollectorRegistry())),
        snapshots=EntitlementSnapshots(db.transactions, cache, clock),
        ledger_outbox=outbox,
        clock=clock,
    )
