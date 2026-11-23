"""The daily analytics projection, idempotent and isolated (G6.1)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
import sqlalchemy as sa
from sqlalchemy import delete, exc

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.ecosystem import EcosystemDashboardReads
from gorbusha.features.analytics.application.ecosystem_projection import EcosystemProjector
from gorbusha.features.analytics.application.pending import mark_pending
from gorbusha.features.analytics.application.projection import AnalyticsProjector
from gorbusha.features.analytics.application.reconcile import AnalyticsReconciler, ReconcilerParts
from gorbusha.features.analytics.application.store import StoreDashboardReads
from gorbusha.features.analytics.application.supplier import SupplierDashboardReads
from gorbusha.features.analytics.channels.http.ecosystem import dashboard_of as ecosystem_contract
from gorbusha.features.analytics.channels.http.store import dashboard_of as store_contract
from gorbusha.features.analytics.channels.http.supplier import dashboard_of
from gorbusha.features.analytics.contracts import ProjectionDrift
from gorbusha.features.analytics.domain.windows import EcosystemPeriod, StorePeriod, SupplierPeriod
from gorbusha.features.analytics.infrastructure.metrics import AnalyticsMetrics
from gorbusha.features.analytics.infrastructure.records import (
    AccountDaily,
    CatalogHealth,
    OrderFunnel,
    ProjectionState,
)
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


async def test_the_projection_matches_the_orders_and_its_catalogue(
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
        result = await projector.rebuild_day(Home.RU, day)
        again = await projector.rebuild_day(Home.RU, day)

    assert result.accounts == 3
    assert again.accounts == 3
    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, store), read_only=True
    ) as session:
        row = await session.get(AccountDaily, (store, day))
        funnel = list(await session.scalars(sa.select(OrderFunnel)))
        assert row is not None
        assert (row.orders, row.purchases, row.average_order) == (
            2,
            Decimal("3600.00"),
            Decimal("1800.00"),
        )
        assert row.out_of_stock == 0
        assert row.catalog_products == 2
        assert {row.status for row in funnel} == {"sent"}
        assert (len(funnel), funnel[0].count) == (1, 2)
    for supplier, _ in offers:
        async with homes.transactions.begin(
            TenancyScope(Home.RU, org_id=supplier), read_only=True
        ) as session:
            row = await session.get(AccountDaily, (supplier, day))
            health = await session.get(CatalogHealth, (supplier, day))
            assert row is not None
            assert health is not None
            assert row.orders == 1
            assert row.margin > 0
            assert (health.products, health.in_stock) == (1, 1)


async def test_a_foreign_store_cannot_read_or_write_another_accounts_day(
    homes: DatabaseAccess,
) -> None:
    mine, theirs = uuid.uuid4(), uuid.uuid4()
    day = datetime.now(UTC).date()
    async with homes.transactions.begin(TenancyScope(Home.RU, uuid.uuid4(), mine)) as session:
        session.add(AccountDaily(account_id=mine, day=day))
    async with homes.transactions.begin(
        TenancyScope(Home.RU, uuid.uuid4(), theirs), read_only=True
    ) as session:
        assert list(await session.scalars(sa.select(AccountDaily))) == []
    with pytest.raises(exc.ProgrammingError, match="row-level security"):
        async with homes.transactions.begin(TenancyScope(Home.RU, uuid.uuid4(), mine)) as session:
            session.add(AccountDaily(account_id=theirs, day=day))


async def test_a_marker_is_written_once_and_cleared_when_the_day_is_rebuilt(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    at = datetime.now(UTC)
    day = BUSINESS.date_of(at)
    for _ in range(2):
        async with homes.transactions.begin(TenancyScope(Home.RU)) as session:
            await mark_pending(session, day, at)
    async with homes.transactions.begin(TenancyScope(Home.RU), read_only=True) as session:
        markers = list(await session.scalars(sa.select(ProjectionState)))
    assert [(row.name, row.state) for row in markers] == [(f"pending:{day.isoformat()}", "pending")]


async def test_the_supplier_dashboard_reads_its_own_revenue_and_omits_dimensions(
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
    supplier, product = offers[0]
    async with open_database_access(
        slot_urls(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as workers:
        await workers.gate.verify_at_start()
        await AnalyticsProjector(workers.transactions, ports(), BUSINESS).rebuild_day(Home.RU, day)
    reads = SupplierDashboardReads(homes.transactions, BUSINESS)
    facts = await reads.read(Home.RU, supplier, SupplierPeriod.MONTH, today=day)
    contract = dashboard_of(facts)
    assert contract.total == Decimal("1200.00")
    assert contract.orders == 1
    assert contract.top_stores[0].name == "Магазин"
    assert contract.top_products[0].id == str(product)
    assert contract.dimensions is None


async def test_the_store_dashboard_reads_its_spend_and_the_same_orders(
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
        await AnalyticsProjector(workers.transactions, ports(), BUSINESS).rebuild_day(Home.RU, day)
    reads = StoreDashboardReads(homes.transactions, BUSINESS)
    facts = await reads.read(Home.RU, store, StorePeriod.MONTH, today=day)
    contract = store_contract(facts)
    assert contract.total == Decimal("3600.00")
    assert contract.active_orders == 2
    assert contract.suppliers == 2
    assert contract.average_order == Decimal("1800.00")
    assert [row.name for row in contract.top_suppliers] == ["Поставщик Б", "Поставщик А"]
    assert contract.categories[0].count == 2
    assert len(contract.recent) == 2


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
