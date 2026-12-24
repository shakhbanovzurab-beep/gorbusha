"""The daily analytics projection, idempotent and isolated (G6.1)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
import sqlalchemy as sa
from sqlalchemy import exc

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.pending import mark_pending
from gorbusha.features.analytics.application.projection import AnalyticsProjector
from gorbusha.features.analytics.application.store import StoreDashboardReads
from gorbusha.features.analytics.application.supplier import SupplierDashboardReads
from gorbusha.features.analytics.channels.http.store import dashboard_of as store_contract
from gorbusha.features.analytics.channels.http.supplier import dashboard_of
from gorbusha.features.analytics.domain.windows import StorePeriod, SupplierPeriod
from gorbusha.features.analytics.infrastructure.records import (
    AccountDaily,
    CatalogHealth,
    OrderFunnel,
    ProjectionState,
)
from gorbusha.features.catalog.contracts.analytics import CATALOG_ANALYTICS
from gorbusha.features.catalog.infrastructure.analytics_reader import CATALOG_ANALYTICS_READER
from gorbusha.features.catalog.infrastructure.records import PriceList, ProductOffer, Vendor
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.contracts.analytics import ORDERS_ANALYTICS
from gorbusha.features.orders.infrastructure.analytics_reader import ORDERS_ANALYTICS_READER
from gorbusha.features.sales.contracts.analytics import SALES_ANALYTICS
from gorbusha.features.sales.infrastructure.analytics_reader import SALES_ANALYTICS_READER
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.test_send import seed, services
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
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


async def offered(db: DatabaseAccess, supplier: uuid.UUID, product: uuid.UUID) -> None:
    """The product in two countries: two positions of the price list, one of them sold out."""
    vendor, price_list = uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(org_id=supplier)) as session:
        session.add(Vendor(id=vendor, org_id=supplier, name="Acme", normalized_name="acme"))
        await session.flush()
        session.add(
            PriceList(
                id=price_list,
                org_id=supplier,
                vendor_id=vendor,
                kind="price",
                file_name="price.csv",
                file_key=f"transient/{price_list}.csv",
                file_size=10,
                status="ready",
                uploaded_at=datetime.now(UTC),
            )
        )
        await session.flush()
        session.add_all(
            ProductOffer(
                id=uuid.uuid4(),
                org_id=supplier,
                product_id=product,
                price_list_id=price_list,
                vendor_id=vendor,
                price=Decimal(1000),
                place_kind="country",
                place_code=country,
                stock=stock,
                sku=f"A-{country}",
                source_name="Phone",
            )
            for country, stock in (("HK", 5), ("JP", 0))
        )


async def test_the_projection_matches_the_orders_and_its_catalogue(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, offers = await seed(db)
    for supplier, product in offers:
        await offered(db, supplier, product)
    drafts, sender, _ = services(db)
    draft = await drafts.create(store, user)
    added = await drafts.add_items(
        store,
        draft.id,
        [AddLine(supplier, product, index + 1) for index, (supplier, product) in enumerate(offers)],
    )
    await sender.send(store, user, added.id)
    day = BUSINESS.date_of(datetime.now(UTC))

    async with open_database_access(
        slot_url(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as workers:
        await workers.gate.verify_at_start()
        projector = AnalyticsProjector(workers.transactions, ports(), BUSINESS)
        result = await projector.rebuild_day(day)
        again = await projector.rebuild_day(day)

    assert result.accounts == 3
    assert again.accounts == 3
    async with db.transactions.begin(TenancyScope(user, store), read_only=True) as session:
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
        async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
            row = await session.get(AccountDaily, (supplier, day))
            health = await session.get(CatalogHealth, (supplier, day))
            assert row is not None
            assert health is not None
            assert row.orders == 1
            assert row.margin > 0
            assert (health.products, health.in_stock, health.out_of_stock) == (2, 1, 1)


async def test_a_foreign_store_cannot_read_or_write_another_accounts_day(
    db: DatabaseAccess,
) -> None:
    mine, theirs = uuid.uuid4(), uuid.uuid4()
    day = datetime.now(UTC).date()
    async with db.transactions.begin(TenancyScope(uuid.uuid4(), mine)) as session:
        session.add(AccountDaily(account_id=mine, day=day))
    async with db.transactions.begin(TenancyScope(uuid.uuid4(), theirs), read_only=True) as session:
        assert list(await session.scalars(sa.select(AccountDaily))) == []
    with pytest.raises(exc.ProgrammingError, match="row-level security"):
        async with db.transactions.begin(TenancyScope(uuid.uuid4(), mine)) as session:
            session.add(AccountDaily(account_id=theirs, day=day))


async def test_a_marker_is_written_once_and_cleared_when_the_day_is_rebuilt(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    at = datetime.now(UTC)
    day = BUSINESS.date_of(at)
    for _ in range(2):
        async with db.transactions.begin(TenancyScope()) as session:
            await mark_pending(session, day, at)
    async with db.transactions.begin(TenancyScope(), read_only=True) as session:
        markers = list(await session.scalars(sa.select(ProjectionState)))
    assert [(row.name, row.state) for row in markers] == [(f"pending:{day.isoformat()}", "pending")]


async def test_the_supplier_dashboard_reads_its_own_revenue_and_omits_dimensions(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, offers = await seed(db)
    drafts, sender, _ = services(db)
    draft = await drafts.create(store, user)
    added = await drafts.add_items(
        store,
        draft.id,
        [AddLine(supplier, product, index + 1) for index, (supplier, product) in enumerate(offers)],
    )
    await sender.send(store, user, added.id)
    day = BUSINESS.date_of(datetime.now(UTC))
    supplier, product = offers[0]
    async with open_database_access(
        slot_url(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as workers:
        await workers.gate.verify_at_start()
        await AnalyticsProjector(workers.transactions, ports(), BUSINESS).rebuild_day(day)
    reads = SupplierDashboardReads(db.transactions, BUSINESS)
    facts = await reads.read(supplier, SupplierPeriod.MONTH, today=day)
    contract = dashboard_of(facts)
    assert contract.total == Decimal("1200.00")
    assert contract.orders == 1
    assert contract.top_stores[0].name == "Магазин"
    assert contract.top_products[0].id == str(product)
    assert contract.dimensions is None


async def test_the_store_dashboard_reads_its_spend_and_the_same_orders(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, offers = await seed(db)
    drafts, sender, _ = services(db)
    draft = await drafts.create(store, user)
    added = await drafts.add_items(
        store,
        draft.id,
        [AddLine(supplier, product, index + 1) for index, (supplier, product) in enumerate(offers)],
    )
    await sender.send(store, user, added.id)
    day = BUSINESS.date_of(datetime.now(UTC))
    async with open_database_access(
        slot_url(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as workers:
        await workers.gate.verify_at_start()
        await AnalyticsProjector(workers.transactions, ports(), BUSINESS).rebuild_day(day)
    reads = StoreDashboardReads(db.transactions, BUSINESS)
    facts = await reads.read(store, StorePeriod.MONTH, today=day)
    contract = store_contract(facts)
    assert contract.total == Decimal("3600.00")
    assert contract.active_orders == 2
    assert contract.suppliers == 2
    assert contract.average_order == Decimal("1800.00")
    assert [row.name for row in contract.top_suppliers] == ["Поставщик Б", "Поставщик А"]
    assert contract.categories[0].count == 2
    assert len(contract.recent) == 2
