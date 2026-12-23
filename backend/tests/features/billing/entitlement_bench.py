"""Subscriptions and cached entitlements over the slot's database and Valkey.

Builds on the catalogue bench (the plan table is restored after each test) and adds a
subscription's rows, the snapshots with a settable clock and a way to take the databases away.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID

import pytest_asyncio
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis
from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert as upsert

from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.billing.application.entitlement_snapshots import EntitlementSnapshots
from gorbusha.features.billing.domain.plans import BillingPeriod
from gorbusha.features.billing.infrastructure.entitlement_cache import EntitlementCache
from gorbusha.features.billing.infrastructure.subscription_records import (
    SubscriptionRecord,
    SubscriptionSegmentRecord,
)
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
    """The snapshots, their cache and the catalogue bench underneath."""

    db: DatabaseAccess
    catalogue: CatalogueBench
    cache: EntitlementCache
    effects: EffectLedger
    snapshots: EntitlementSnapshots
    outbox: EventOutbox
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
        """Write a monthly subscription to the plan `(id, slug)`; its new version.

        The row's version grows and the cached snapshot's floor is raised before the commit,
        so the next read after the commit sees the change.
        """
        values = {
            "plan_id": UUID(plan[0]),
            "billing_period": BillingPeriod.MONTH.value,
            "started_at": self.clock.now - timedelta(days=1),
            "expires_at": self.clock.now + lasting,
            "auto_renew": False,
            "trial": False,
        }
        statement = (
            upsert(SubscriptionRecord)
            .values(id=new_id(), user_id=owner, **values)
            .on_conflict_do_update(
                index_elements=[SubscriptionRecord.user_id],
                set_={
                    **values,
                    "version": SubscriptionRecord.version + 1,
                    "updated_at": func.now(),
                },
            )
            .returning(SubscriptionRecord.version)
        )
        segments = SubscriptionSegmentRecord
        async with self.db.transactions.begin(TenancyScope(owner)) as session:
            version = int((await session.execute(statement)).scalar_one())
            await session.execute(delete(segments).where(segments.user_id == owner))
            session.add_all(
                segments(
                    id=new_id(), user_id=owner, plan_id=plan_id, position=position,
                    remaining_days=days,
                )
                for position, (plan_id, days) in enumerate(queued, start=1)
            )  # fmt: skip
            await self.cache.raise_floor(owner, version)
        return version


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
        effects=EffectLedger(EffectKeyMetrics(CollectorRegistry())),
        snapshots=EntitlementSnapshots(db.transactions, cache, clock),
        outbox=outbox,
        clock=clock,
    )
