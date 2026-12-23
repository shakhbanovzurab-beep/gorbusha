"""The order list is read by pages, and the numbers beside it cover the whole history."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.cursor import InvalidCursorError
from gorbusha.core.pagination.page import PageRequest
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.application.facts import OrderFacts
from gorbusha.features.orders.application.order_list import OrderFilter, OrderLists
from gorbusha.features.orders.domain.orders import OrderStatus
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.orders.test_send import seed, services
from tests.harness.database_access import DatabaseAccess

STATUSES = tuple(OrderStatus)
MOMENT = datetime(2026, 12, 1, 9, tzinfo=UTC)


async def history(
    db: DatabaseAccess, count: int
) -> tuple[ActorContext, list[tuple[uuid.UUID, uuid.UUID]]]:
    """A store with `count` orders, taking turns over the suppliers and the statuses."""
    store, user, offers = await seed(db)
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        for index in range(count):
            supplier, product = offers[index % len(offers)]
            order_id = uuid.uuid4()
            session.add(
                Order(
                    id=order_id,
                    number=f"T-{store.hex[:6]}-{index}",
                    org_id=store,
                    supplier_org_id=supplier,
                    store_name="Магазин",
                    store_phone="+7 912 000-11-22" if index == 1 else "",
                    supplier_name=f"Снимок {index % len(offers)}",
                    status=STATUSES[index % len(STATUSES)],
                    # По два заказа в одну секунду: порядок внутри неё держит номер строки.
                    created_at=MOMENT + timedelta(seconds=index // 2),
                    updated_at=MOMENT,
                )
            )
            await session.flush()
            session.add(
                OrderItem(
                    id=uuid.uuid4(),
                    order_id=order_id,
                    org_id=store,
                    supplier_org_id=supplier,
                    product_id=product,
                    name=f"Phone Pro-{index:03}x",
                    quantity=2,
                    price=Decimal("10.50"),
                )
            )
    return ActorContext(store, user, AccountKind.STORE), offers


async def read_all(lists: OrderLists, actor: ActorContext, size: int) -> list[OrderFacts]:
    found: list[OrderFacts] = []
    cursor: str | None = None
    while True:
        page = await lists.page(actor, OrderFilter(), PageRequest(size, cursor))
        assert len(page.items) <= size
        found.extend(page.items)
        cursor = page.next_cursor
        if cursor is None:
            return found


async def test_pages_give_every_order_once_newest_first(db: DatabaseAccess) -> None:
    actor, _ = await history(db, 11)
    lists = services(db)[2].lists

    paged = await read_all(lists, actor, 3)

    assert len(paged) == 11
    assert [order.id for order in paged] == [order.id for order in await read_all(lists, actor, 50)]
    assert [order.created_at for order in paged] == sorted(
        (order.created_at for order in paged), reverse=True
    )
    assert all(len(order.items) == 1 for order in paged)


async def test_an_order_that_arrives_between_pages_neither_repeats_nor_hides_one(
    db: DatabaseAccess,
) -> None:
    actor, _ = await history(db, 6)
    lists = services(db)[2].lists
    expected = {order.id for order in await read_all(lists, actor, 50)}
    first = await lists.page(actor, OrderFilter(), PageRequest(2))

    async with db.transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
        session.add(
            Order(
                id=uuid.uuid4(),
                number=f"T-{actor.org_id.hex[:6]}-new",
                org_id=actor.org_id,
                supplier_org_id=first.items[0].supplier_id,
                store_name="Магазин",
                supplier_name="Поставщик",
                created_at=MOMENT + timedelta(days=1),
            )
        )
    rest = await lists.page(actor, OrderFilter(), PageRequest(50, first.next_cursor))

    seen = [order.id for order in (*first.items, *rest.items)]
    assert len(seen) == len(set(seen))
    assert set(seen) == expected


async def test_filters_narrow_by_statuses_the_other_side_and_a_text(db: DatabaseAccess) -> None:
    actor, offers = await history(db, 12)
    lists = services(db)[2].lists

    async def numbers(filters: OrderFilter) -> set[int]:
        page = await lists.page(actor, filters, PageRequest(50))
        return {int(order.number.rsplit("-", 1)[1]) for order in page.items}

    assert await numbers(OrderFilter((OrderStatus.SENT, OrderStatus.SHIPPED))) == {0, 3, 6, 9}
    assert await numbers(OrderFilter(counterparty=offers[1][0])) == {1, 3, 5, 7, 9, 11}
    assert await numbers(OrderFilter(text="phone pro-007x")) == {7}
    assert await numbers(OrderFilter(text="912 000")) == {1}
    assert await numbers(OrderFilter((OrderStatus.SENT,), offers[1][0])) == set()


async def test_the_numbers_cover_the_history_that_no_page_shows(db: DatabaseAccess) -> None:
    actor, offers = await history(db, 13)
    lists = services(db)[2].lists

    counts = await lists.counts(actor)
    summary = await lists.summary(actor)

    assert counts == {status: 3 if status is OrderStatus.SENT else 2 for status in OrderStatus}
    assert summary.statuses == counts
    assert summary.amount == Decimal("10.50") * 2 * (13 - counts[OrderStatus.CANCELLED])
    assert {item.id: item.orders for item in summary.counterparties} == {
        offers[0][0]: 7,
        offers[1][0]: 6,
    }
    # Имя контрагента — сегодняшнее, а не снимок из заказа.
    assert not any(item.name.startswith("Снимок") for item in summary.counterparties)


async def test_the_other_side_counts_its_own_orders_and_a_stranger_none(
    db: DatabaseAccess,
) -> None:
    actor, offers = await history(db, 8)
    lists = services(db)[2].lists
    supplier = ActorContext(offers[0][0], uuid.uuid4(), AccountKind.SUPPLIER)
    stranger = ActorContext(uuid.uuid4(), uuid.uuid4(), AccountKind.SUPPLIER)

    assert sum((await lists.counts(supplier)).values()) == 4
    assert [item.id for item in (await lists.summary(supplier)).counterparties] == [actor.org_id]
    assert sum((await lists.counts(stranger)).values()) == 0
    assert (await lists.summary(stranger)).amount == 0


async def test_a_cursor_of_another_list_is_refused(db: DatabaseAccess) -> None:
    actor, _ = await history(db, 1)

    with pytest.raises(InvalidCursorError):
        await services(db)[2].lists.page(actor, OrderFilter(), PageRequest(5, "bm90LWEtY3Vyc29y"))
