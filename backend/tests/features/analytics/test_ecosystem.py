"""The operator's ecosystem projection: both homes once and its reconciliation (G6.4)."""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import delete

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.ecosystem import EcosystemDashboardReads
from gorbusha.features.analytics.application.ecosystem_projection import EcosystemProjector
from gorbusha.features.analytics.application.projection import AnalyticsProjector
from gorbusha.features.analytics.application.reconcile import AnalyticsReconciler, ReconcilerParts
from gorbusha.features.analytics.channels.http.ecosystem_views import (
    dashboard_of as ecosystem_contract,
)
from gorbusha.features.analytics.contracts import ProjectionDrift
from gorbusha.features.analytics.domain.windows import EcosystemPeriod
from gorbusha.features.analytics.infrastructure.metrics import AnalyticsMetrics
from gorbusha.features.analytics.infrastructure.records import AccountDaily, ProjectionState
from gorbusha.features.catalog.contracts.analytics import CATALOG_ANALYTICS
from gorbusha.features.catalog.infrastructure.analytics_reader import CATALOG_ANALYTICS_READER
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.contracts.analytics import ORDERS_ANALYTICS
from gorbusha.features.orders.infrastructure.analytics_reader import ORDERS_ANALYTICS_READER
from gorbusha.features.orders.infrastructure.records import Order
from gorbusha.features.sales.contracts.analytics import SALES_ANALYTICS
from gorbusha.features.sales.infrastructure.analytics_reader import SALES_ANALYTICS_READER
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.test_send import seed, services
from tests.harness.connections import fetch_rows
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_urls,
)
from tests.harness.run_slot import RunSlot

BUSINESS = BusinessCalendar.named("Europe/Moscow")


def ports() -> PortDirectory:
    directory = PortDirectory()
    directory.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            ORDERS_ANALYTICS.bind(ORDERS_ANALYTICS_READER),
            CATALOG_ANALYTICS.bind(CATALOG_ANALYTICS_READER),
            SALES_ANALYTICS.bind(SALES_ANALYTICS_READER),
        ]
    )
    return directory


async def test_the_ecosystem_counts_both_homes_once(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, offers = await seed(homes)
    drafts, sender, _ = services(homes)
    draft = await drafts.create(Home.RU, store, user)
    added = await drafts.add_items(
        Home.RU,
        store,
        draft.id,
        [AddLine(supplier, product, index + 1) for index, (supplier, product) in enumerate(offers)],
    )
    await sender.send(Home.RU, store, user, added.id)
    day = BUSINESS.date_of(datetime.now(UTC))
    async with open_database_access(
        slot_urls(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as workers:
        await workers.gate.verify_at_start()
        await EcosystemProjector(workers.transactions, ports(), BUSINESS).rebuild_day(day)
    facts = await EcosystemDashboardReads(homes.transactions, BUSINESS).read(
        EcosystemPeriod.MONTH, today=day
    )
    contract = ecosystem_contract(facts)
    assert (contract.orders.count, contract.orders.units) == (2, 3)
    assert contract.orders.amount == Decimal("3600.00")
    assert (contract.stores.total, contract.suppliers.total) == (1, 2)
    assert contract.stores.new_in_period == 1
    assert len(contract.top_stores) == 1
    assert len(contract.top_suppliers) == 2
    assert contract.catalog.products == 2
    assert contract.orders.statuses[0].count == 2
    assert len(contract.recent) == 2
    assert (contract.finance.orders, contract.finance.gmv, contract.finance.active_stores) == (
        2,
        Decimal("3600.00"),
        1,
    )
    assert (
        len(contract.supplier_rows),
        len(contract.store_rows),
        contract.store_rows[0].orders,
    ) == (
        2,
        1,
        2,
    )


async def test_reconciliation_detects_a_deleted_source_and_rebuilds_the_day(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, offers = await seed(homes)
    drafts, sender, _ = services(homes)
    draft = await drafts.create(Home.RU, store, user)
    added = await drafts.add_items(
        Home.RU,
        store,
        draft.id,
        [AddLine(supplier, product, index + 1) for index, (supplier, product) in enumerate(offers)],
    )
    await sender.send(Home.RU, store, user, added.id)
    day = BUSINESS.date_of(datetime.now(UTC))
    async with open_database_access(
        slot_urls(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as workers:
        await workers.gate.verify_at_start()
        projector = AnalyticsProjector(workers.transactions, ports(), BUSINESS)
        await projector.rebuild_day(Home.RU, day)
        async with homes.transactions.begin(TenancyScope(Home.RU, user, store)) as session:
            await session.execute(delete(Order).where(Order.supplier_org_id == offers[0][0]))
        metrics = AnalyticsMetrics(workers.registry)
        reconciler = AnalyticsReconciler(
            workers.transactions,
            ports(),
            ReconcilerParts(projector, EventOutbox(EventTypes((ProjectionDrift,))), metrics),
            BUSINESS,
        )
        assert await reconciler.reconcile_range(Home.RU, 1) == 2
        assert metrics.value(Home.RU) == 2
        assert await reconciler.reconcile_range(Home.RU, 1) == 0
    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, store), read_only=True
    ) as session:
        row = await session.get(AccountDaily, (store, day))
        assert row is not None
        assert (row.orders, row.purchases) == (1, Decimal("2400.00"))
    events = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT event_type FROM outbox_messages WHERE event_type = %s",
        ("analytics.projection.drift",),
    )
    assert events == [{"event_type": "analytics.projection.drift"}]
    async with homes.transactions.begin(TenancyScope(Home.RU), read_only=True) as session:
        state = await session.get(ProjectionState, "analytics.reconcile")
        assert state is not None
        assert state.state == "ok"
