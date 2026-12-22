"""What the nightly reconciliation expects of a day, against what a rebuild writes (G6.5)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.analytics.application.projection import AnalyticsProjector
from gorbusha.features.analytics.application.reconcile import (
    AnalyticsReconciler,
    Expected,
    ReconcilerParts,
    expected_numbers,
)
from gorbusha.features.analytics.contracts import ProjectionDrift
from gorbusha.features.analytics.infrastructure.metrics import AnalyticsMetrics
from gorbusha.features.analytics.infrastructure.records import AccountDaily
from gorbusha.features.orders.contracts.analytics import OrderLineSnapshot, OrderSnapshot
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from gorbusha.features.sales.contracts.analytics import StoreSalesTotals
from gorbusha.features.workspaces.contracts import AccountFacts, AccountKind, AccountStatus
from tests.features.analytics.test_projection import BUSINESS, ports
from tests.features.orders.test_send import seed
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot


async def add_order(
    db: DatabaseAccess, user: uuid.UUID, store: uuid.UUID, seller: uuid.UUID
) -> None:
    """One sent order of 1 200 roubles from the store to the seller."""
    order = uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        session.add(
            Order(
                id=order,
                number=f"T-{order.hex[:8]}",
                org_id=store,
                supplier_org_id=seller,
                store_name="Магазин",
                supplier_name="Продавец",
            )
        )
        await session.flush()
        session.add(
            OrderItem(
                id=uuid.uuid4(),
                order_id=order,
                org_id=store,
                supplier_org_id=seller,
                product_id=uuid.uuid4(),
                name="Phone",
                quantity=1,
                price=Decimal(1200),
                cost=Decimal(1000),
            )
        )


async def test_an_order_a_store_sent_to_itself_is_not_a_drift(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, offers = await seed(db)
    await add_order(db, user, store, store)
    await add_order(db, user, store, offers[0][0])
    day = BUSINESS.date_of(datetime.now(UTC))
    async with open_database_access(
        slot_url(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as workers:
        await workers.gate.verify_at_start()
        projector = AnalyticsProjector(workers.transactions, ports(), BUSINESS)
        await projector.rebuild_day(day)
        reconciler = AnalyticsReconciler(
            workers.transactions,
            ports(),
            ReconcilerParts(
                projector,
                EventOutbox(EventTypes((ProjectionDrift,))),
                AnalyticsMetrics(workers.registry),
            ),
            BUSINESS,
        )
        assert await reconciler.reconcile_range(1) == 0
    async with db.transactions.begin(TenancyScope(user, store), read_only=True) as session:
        row = await session.get(AccountDaily, (store, day))
        assert row is not None
        assert (row.orders, row.purchases) == (1, Decimal(1200))


def account(kind: AccountKind) -> AccountFacts:
    return AccountFacts(
        org_id=uuid.uuid4(),
        kind=kind,
        status=AccountStatus.ACTIVE,
        name="Аккаунт",
        legal_name="",
        city="",
        address="",
        contact_name="",
        phone="",
        email="",
        since=None,
        plan_id=None,
        supplier=None,
        store=None,
    )


def order(
    store: AccountFacts, seller: AccountFacts, *, status: str = "sent", store_deleted: bool = False
) -> OrderSnapshot:
    """An order of 100 roubles."""
    line = OrderLineSnapshot(uuid.uuid4(), "Phone", None, 1, Decimal(100), Decimal(80))
    return OrderSnapshot(
        id=uuid.uuid4(),
        number="T-1",
        store_org_id=store.org_id,
        supplier_org_id=seller.org_id,
        store_name=store.name,
        supplier_name=seller.name,
        status=status,
        created_at=datetime.now(UTC),
        items=(line,),
        store_deleted=store_deleted,
    )


def test_each_account_is_expected_to_hold_only_the_side_of_its_kind() -> None:
    store, other, supplier = (
        account(AccountKind.STORE),
        account(AccountKind.STORE),
        account(AccountKind.SUPPLIER),
    )
    orders = [
        order(store, supplier),
        order(store, supplier, status="cancelled"),
        order(store, supplier, store_deleted=True),
        order(store, other),
        order(store, store),
    ]
    sales = {store.org_id: StoreSalesTotals(count=1, revenue=Decimal(30), margin=Decimal(5))}

    expected = expected_numbers(
        {row.org_id: row for row in (store, other, supplier)}, orders, sales
    )

    assert expected == {
        store.org_id: Expected(orders=2, purchases=Decimal(200), revenue=Decimal(30)),
        supplier.org_id: Expected(orders=2, revenue=Decimal(200)),
    }
