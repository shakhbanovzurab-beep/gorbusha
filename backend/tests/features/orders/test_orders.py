"""Both sides read and move the same order (G2.4)."""

import uuid

import pytest
import sqlalchemy as sa

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox, UnlistedEventError
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.market_stock import MarketStockService
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.application.orders import OrdersView
from gorbusha.features.orders.domain.orders import OrderStatus
from gorbusha.features.orders.infrastructure.records import Order, OrderReservation
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATAR_URLS, PUBLIC_ACCOUNTS
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.fakes import NoAvatars
from tests.features.orders.test_send import seed, services
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def sent_order(db: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    store, user, offers = await seed(db)
    drafts, sender, _ = services(db)
    supplier, product = offers[0]
    draft = await drafts.create(store, user)
    added = await drafts.add_items(store, draft.id, [AddLine(supplier, product, 2)])
    [order] = await sender.send(store, user, added.id)
    return store, user, supplier, order.id


def supplier_context(store: uuid.UUID, user: uuid.UUID, supplier: uuid.UUID) -> ActorContext:
    del store, user
    return ActorContext(supplier, uuid.uuid4(), AccountKind.SUPPLIER)


def store_context(store: uuid.UUID, user: uuid.UUID) -> ActorContext:
    return ActorContext(store, user, AccountKind.STORE)


async def test_the_supplier_moves_the_order_and_the_store_receives_it(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, supplier, order_id = await sent_order(db)
    _, _, orders = services(db)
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
    async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
        listing = await session.scalar(sa.select(MarketListing))
        [reservation] = list(await session.scalars(sa.select(OrderReservation)))
    assert listing is not None
    assert reservation.state == "consumed"
    assert (listing.stock, listing.reserved_stock) == (3, 0)
    events = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT event_type FROM outbox_messages WHERE event_type = %s",
        ("orders.order.status_changed",),
    )
    assert len(events) == 4


async def test_an_illegal_transition_is_refused(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    store, user, supplier, order_id = await sent_order(db)
    _, _, orders = services(db)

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


async def test_cancelling_releases_the_reservation(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    store, user, supplier, order_id = await sent_order(db)
    _, _, orders = services(db)

    cancelled = await orders.transition(
        supplier_context(store, user, supplier), order_id, OrderStatus.CANCELLED.value
    )

    async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
        listing = await session.scalar(sa.select(MarketListing))
        [reservation] = list(await session.scalars(sa.select(OrderReservation)))
    assert cancelled.status == "cancelled"
    assert listing is not None
    assert (listing.stock, listing.reserved_stock) == (5, 0)
    assert reservation.state == "released"


async def test_the_two_sides_read_only_their_own_orders(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, supplier, _ = await sent_order(db)
    _, _, orders = services(db)

    assert len(await orders.list_orders(store_context(store, user))) == 1
    assert len(await orders.list_orders(supplier_context(store, user, supplier))) == 1
    assert (
        await orders.list_orders(ActorContext(uuid.uuid4(), uuid.uuid4(), AccountKind.STORE))
    ) == ()


async def test_deleting_an_order_hides_it_only_for_the_initiating_side(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, supplier, order_id = await sent_order(db)
    _, _, orders = services(db)

    await orders.delete(supplier_context(store, user, supplier), order_id)

    assert await orders.list_orders(supplier_context(store, user, supplier)) == ()
    visible_to_store = await orders.list_orders(store_context(store, user))
    assert [order.id for order in visible_to_store] == [order_id]
    assert (await orders.get(store_context(store, user), order_id)).id == order_id
    async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
        listing = await session.scalar(sa.select(MarketListing))
        reservations = list(await session.scalars(sa.select(OrderReservation)))
    assert listing is not None
    assert listing.reserved_stock == 2
    assert len(reservations) == 1
    assert reservations[0].state == "held"
    events = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT event_type FROM outbox_messages WHERE event_type = %s",
        ("orders.order.deleted",),
    )
    assert len(events) == 1


async def test_the_other_side_still_moves_an_order_the_first_side_hid(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, supplier, order_id = await sent_order(db)
    _, _, orders = services(db)
    await orders.delete(store_context(store, user), order_id)

    moved = await orders.transition(
        supplier_context(store, user, supplier), order_id, OrderStatus.PROCESSING.value
    )

    assert moved.status == "processing"
    assert await orders.list_orders(store_context(store, user)) == ()
    supplier_orders = await orders.list_orders(supplier_context(store, user, supplier))
    assert [order.status for order in supplier_orders] == ["processing"]


async def test_a_foreign_store_cannot_delete_an_order(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, supplier, order_id = await sent_order(db)
    _, _, orders = services(db)
    foreign = ActorContext(uuid.uuid4(), uuid.uuid4(), AccountKind.STORE)

    deleted = await orders.bulk_delete(foreign, (order_id,))

    assert deleted == 0
    assert len(await orders.list_orders(store_context(store, user))) == 1
    assert len(await orders.list_orders(supplier_context(store, user, supplier))) == 1


async def test_deleting_twice_from_the_other_side_hides_both_views(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, supplier, order_id = await sent_order(db)
    _, _, orders = services(db)

    assert await orders.bulk_delete(supplier_context(store, user, supplier), (order_id,)) == 1
    assert await orders.bulk_delete(supplier_context(store, user, supplier), (order_id,)) == 0
    assert await orders.bulk_delete(store_context(store, user), (order_id,)) == 1

    assert await orders.list_orders(store_context(store, user)) == ()
    assert await orders.list_orders(supplier_context(store, user, supplier)) == ()


async def test_a_bulk_transition_moves_allowed_orders_and_skips_the_rest(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, supplier, order_id = await sent_order(db)
    _, _, orders = services(db)
    actor = supplier_context(store, user, supplier)

    moved = await orders.bulk_transition(actor, (order_id,), OrderStatus.PROCESSING.value)
    repeated = await orders.bulk_transition(actor, (order_id,), OrderStatus.PROCESSING.value)
    cancelled = await orders.bulk_transition(actor, (order_id,), OrderStatus.CANCELLED.value)

    assert (moved.updated, moved.skipped) == (1, 0)
    assert (repeated.updated, repeated.skipped) == (0, 1)
    assert (cancelled.updated, cancelled.skipped) == (1, 0)


async def test_orders_search_their_number_or_a_company(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, _supplier, _ = await sent_order(db)
    _, _, orders = services(db)
    actor = store_context(store, user)
    [order] = await orders.list_orders(actor)

    by_number = await orders.list_orders(actor, text=order.number)
    by_company = await orders.list_orders(actor, text=order.store_name[:5])
    missing = await orders.list_orders(actor, text="иголка")

    assert [found.id for found in by_number] == [order.id]
    assert [found.id for found in by_company] == [order.id]
    assert missing == ()


async def test_a_failed_delivery_rolls_back_the_stock_and_the_order_together(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, supplier, order_id = await sent_order(db)
    _, _, good = services(db)
    supplier_actor = supplier_context(store, user, supplier)
    for target in (OrderStatus.PROCESSING, OrderStatus.PACKED, OrderStatus.SHIPPED):
        await good.transition(supplier_actor, order_id, target.value)
    directory = PortDirectory()
    directory.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            PUBLIC_ACCOUNTS.bind(AccountDirectory()),
            ACCOUNT_AVATAR_URLS.bind(NoAvatars()),
            MARKET_STOCK.bind(MarketStockService(db.transactions, directory)),
        ]
    )
    broken = OrdersView(db.transactions, directory, EventOutbox(EventTypes(())))

    with pytest.raises(UnlistedEventError):
        await broken.transition(store_context(store, user), order_id, OrderStatus.DELIVERED.value)

    async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
        listing = await session.scalar(sa.select(MarketListing))
        [reservation] = list(await session.scalars(sa.select(OrderReservation)))
        [order] = list(await session.scalars(sa.select(Order)))
    assert listing is not None
    assert (listing.stock, listing.reserved_stock) == (5, 2)
    assert reservation.state == "held"
    assert order.status == "shipped"
