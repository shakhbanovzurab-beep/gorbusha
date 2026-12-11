"""The order tables and their isolation (G2.1)."""

import uuid
from decimal import Decimal

import pytest
import sqlalchemy as sa
from sqlalchemy import exc

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.orders.infrastructure.records import (
    Order,
    OrderDraft,
    OrderDraftItem,
    OrderEvent,
    OrderItem,
    OrderReservation,
)
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

TABLES = (
    "order_drafts",
    "order_draft_items",
    "orders",
    "order_items",
    "order_events",
    "order_reservations",
)


async def test_the_order_tables_exist(run_slot: RunSlot) -> None:
    for table in TABLES:
        exists = await fetch_value(
            run_slot.claimed.connection,
            "SELECT to_regclass(%s) IS NOT NULL",
            (f"public.{table}",),
        )
        assert exists is True, table


async def test_a_foreign_store_and_supplier_see_only_their_side(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    store, other_store, supplier, other_supplier = (uuid.uuid4() for _ in range(4))
    order_id = uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        session.add(
            Order(
                id=order_id,
                number="ЗК-00001",
                org_id=store,
                supplier_org_id=supplier,
                store_name="Store",
                supplier_name="Supplier",
            )
        )
        await session.flush()
        session.add(
            OrderItem(
                id=uuid.uuid4(),
                order_id=order_id,
                org_id=store,
                supplier_org_id=supplier,
                product_id=uuid.uuid4(),
                name="Phone",
                quantity=1,
                price=Decimal("1000"),
            )
        )
        session.add(
            OrderEvent(
                id=uuid.uuid4(),
                order_id=order_id,
                org_id=store,
                supplier_org_id=supplier,
                to_status="sent",
                actor_side="store",
            )
        )

    async with db.transactions.begin(TenancyScope(user, store), read_only=True) as session:
        assert [row.number for row in await session.scalars(sa.select(Order))] == ["ЗК-00001"]

    async with db.transactions.begin(TenancyScope(user, supplier), read_only=True) as session:
        assert [row.number for row in await session.scalars(sa.select(Order))] == ["ЗК-00001"]
        assert len(list(await session.scalars(sa.select(OrderItem)))) == 1
        assert len(list(await session.scalars(sa.select(OrderEvent)))) == 1

    for foreign in (other_store, other_supplier):
        async with db.transactions.begin(TenancyScope(user, foreign), read_only=True) as session:
            assert list(await session.scalars(sa.select(Order))) == []
            assert list(await session.scalars(sa.select(OrderItem))) == []


async def test_a_foreign_store_cannot_read_a_draft(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, store, other = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        draft = OrderDraft(id=uuid.uuid4(), org_id=store, user_id=user)
        session.add(draft)
        await session.flush()
        session.add(
            OrderDraftItem(
                id=uuid.uuid4(),
                org_id=store,
                draft_id=draft.id,
                supplier_org_id=uuid.uuid4(),
                product_id=uuid.uuid4(),
                name="Phone",
                quantity=2,
                price=Decimal("1000"),
            )
        )

    async with db.transactions.begin(TenancyScope(user, other), read_only=True) as session:
        assert list(await session.scalars(sa.select(OrderDraft))) == []
        assert list(await session.scalars(sa.select(OrderDraftItem))) == []

    with pytest.raises(exc.ProgrammingError, match="row-level security"):
        async with db.transactions.begin(TenancyScope(user, store)) as session:
            session.add(OrderDraft(id=uuid.uuid4(), org_id=other, user_id=user))


async def test_the_timeline_is_append_only(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, store, supplier = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    order_id = uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        session.add(
            Order(
                id=order_id,
                number="ЗК-00003",
                org_id=store,
                supplier_org_id=supplier,
                store_name="Store",
                supplier_name="Supplier",
            )
        )
        await session.flush()
        session.add(
            OrderEvent(
                id=uuid.uuid4(),
                order_id=order_id,
                org_id=store,
                supplier_org_id=supplier,
                to_status="sent",
                actor_side="store",
            )
        )

    with pytest.raises(exc.ProgrammingError, match="permission denied"):
        async with db.transactions.begin(TenancyScope(user, store)) as session:
            await session.execute(
                sa.update(OrderEvent)
                .where(OrderEvent.order_id == order_id)
                .values(note="rewritten")
            )


async def test_reservations_are_unique_per_order_and_product(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, store, supplier = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    order_id, product = uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        session.add(
            Order(
                id=order_id,
                number="ЗК-00002",
                org_id=store,
                supplier_org_id=supplier,
                store_name="Store",
                supplier_name="Supplier",
            )
        )
        await session.flush()
        session.add(
            OrderReservation(
                id=uuid.uuid4(),
                order_id=order_id,
                org_id=store,
                supplier_org_id=supplier,
                product_id=product,
                quantity=2,
            )
        )

    with pytest.raises(exc.IntegrityError):
        async with db.transactions.begin(TenancyScope(user, store)) as session:
            session.add(
                OrderReservation(
                    id=uuid.uuid4(),
                    order_id=order_id,
                    org_id=store,
                    supplier_org_id=supplier,
                    product_id=product,
                    quantity=1,
                )
            )
