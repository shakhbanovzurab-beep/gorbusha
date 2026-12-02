"""Both sides read and move the same order (G2.4)."""

import uuid

import pytest
import sqlalchemy as sa

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.infrastructure.records import MarketListing
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.application.orders import ActorContext
from gorbusha.features.orders.domain.orders import OrderStatus
from gorbusha.features.orders.infrastructure.records import OrderReservation
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.orders.test_send import seed, services
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def sent_order(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    store, user, offers = await seed(homes)
    drafts, sender, _ = services(homes)
    supplier, product = offers[0]
    draft = await drafts.create(Home.RU, store, user)
    added = await drafts.add_items(Home.RU, store, draft.id, [AddLine(supplier, product, 2)])
    [order] = await sender.send(Home.RU, store, user, added.id)
    return store, user, supplier, order.id


def supplier_context(store: uuid.UUID, user: uuid.UUID, supplier: uuid.UUID) -> ActorContext:
    del store, user
    return ActorContext(Home.RU, supplier, uuid.uuid4(), AccountKind.SUPPLIER)


def store_context(store: uuid.UUID, user: uuid.UUID) -> ActorContext:
    return ActorContext(Home.RU, store, user, AccountKind.STORE)


async def test_the_supplier_moves_the_order_and_the_store_receives_it(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, supplier, order_id = await sent_order(homes)
    _, _, orders = services(homes)
    supplier_actor = supplier_context(store, user, supplier)

    for target in (OrderStatus.PROCESSING, OrderStatus.PACKED, OrderStatus.SHIPPED):
        await orders.transition(supplier_actor, order_id, target.value)
    delivered = await orders.transition(
        store_context(store, user), order_id, OrderStatus.DELIVERED.value
    )

    assert delivered.status == "delivered"
    assert delivered.payment == "paid"
    assert [event.to_status for event in delivered.events] == [
        "sent",
        "processing",
        "packed",
        "shipped",
        "delivered",
    ]
    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=supplier), read_only=True
    ) as session:
        listing = await session.scalar(sa.select(MarketListing))
        [reservation] = list(await session.scalars(sa.select(OrderReservation)))
    assert listing is not None
    assert reservation.state == "consumed"
    assert (listing.stock, listing.reserved_stock) == (3, 0)
    events = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT event_type FROM outbox_messages WHERE event_type = %s",
        ("orders.order.status_changed",),
    )
    assert len(events) == 4


async def test_an_illegal_transition_is_refused(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    store, user, supplier, order_id = await sent_order(homes)
    _, _, orders = services(homes)

    with pytest.raises(AppError) as raised:
        await orders.transition(store_context(store, user), order_id, OrderStatus.PROCESSING.value)

    assert raised.value.code == "order_transition_invalid"
    with pytest.raises(AppError) as supplier_refused:
        await orders.transition(
            supplier_context(store, user, supplier),
            order_id,
            OrderStatus.DELIVERED.value,
        )
    assert supplier_refused.value.code == "order_transition_invalid"


async def test_cancelling_releases_the_reservation(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, supplier, order_id = await sent_order(homes)
    _, _, orders = services(homes)

    cancelled = await orders.transition(
        supplier_context(store, user, supplier), order_id, OrderStatus.CANCELLED.value
    )

    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=supplier), read_only=True
    ) as session:
        listing = await session.scalar(sa.select(MarketListing))
        [reservation] = list(await session.scalars(sa.select(OrderReservation)))
    assert cancelled.status == "cancelled"
    assert listing is not None
    assert (listing.stock, listing.reserved_stock) == (5, 0)
    assert reservation.state == "released"


async def test_the_two_sides_read_only_their_own_orders(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, supplier, _ = await sent_order(homes)
    _, _, orders = services(homes)

    assert len(await orders.list_orders(store_context(store, user))) == 1
    assert len(await orders.list_orders(supplier_context(store, user, supplier))) == 1
    assert (
        await orders.list_orders(
            ActorContext(Home.RU, uuid.uuid4(), uuid.uuid4(), AccountKind.STORE)
        )
    ) == ()


async def test_orders_search_their_number_or_a_company(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, _supplier, _ = await sent_order(homes)
    _, _, orders = services(homes)
    actor = store_context(store, user)
    [order] = await orders.list_orders(actor)

    by_number = await orders.list_orders(actor, text=order.number)
    by_company = await orders.list_orders(actor, text=order.store_name[:5])
    missing = await orders.list_orders(actor, text="иголка")

    assert [found.id for found in by_number] == [order.id]
    assert [found.id for found in by_company] == [order.id]
    assert missing == ()
