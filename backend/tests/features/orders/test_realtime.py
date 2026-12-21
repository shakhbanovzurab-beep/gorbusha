"""New orders and status changes reach both sides' live streams (orders realtime)."""

import uuid
from collections.abc import AsyncGenerator
from typing import Any

from redis.asyncio import Redis

from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.application.realtime import (
    OrderStatusChange,
    OrderTopics,
    account_topic,
)
from tests.features.orders.test_orders import sent_order, store_context, supplier_context
from tests.features.orders.test_send import seed, services
from tests.harness.database_access import DatabaseAccess


async def _frame(stream: AsyncGenerator[dict[str, Any] | None]) -> dict[str, Any]:
    while True:
        frame = await anext(stream)
        if frame is not None:
            return frame


async def test_a_status_change_is_published_to_both_sides(
    db: DatabaseAccess, valkey: Redis
) -> None:
    store, user, supplier, order_id = await sent_order(db)
    topics = OrderTopics(valkey)
    _, _, orders = services(db, topics)
    store_stream = topics.stream(store)
    supplier_stream = topics.stream(supplier)
    assert await _frame(store_stream) == {"type": "hello"}
    assert await _frame(supplier_stream) == {"type": "hello"}
    try:
        await orders.transition(supplier_context(store, user, supplier), order_id, "processing")
        expected = {
            "type": "order.status_changed",
            "order_id": str(order_id),
            "status": "processing",
            "payment": "pending",
        }
        assert await _frame(store_stream) == expected
        assert await _frame(supplier_stream) == expected

        for target in ("packed", "shipped"):
            await orders.transition(supplier_context(store, user, supplier), order_id, target)
            assert await _frame(store_stream) == {**expected, "status": target}
            assert await _frame(supplier_stream) == {**expected, "status": target}
        delivered = await orders.transition(store_context(store, user), order_id, "delivered")
        final = {**expected, "status": "delivered", "payment": "paid"}
        assert await _frame(store_stream) == final
        assert await _frame(supplier_stream) == final
        assert (delivered.status, delivered.payment) == ("delivered", "paid")
    finally:
        await store_stream.aclose()
        await supplier_stream.aclose()


async def test_a_bulk_status_change_publishes_every_moved_order(
    db: DatabaseAccess, valkey: Redis
) -> None:
    store, user, supplier, order_id = await sent_order(db)
    topics = OrderTopics(valkey)
    _, _, orders = services(db, topics)
    store_stream = topics.stream(store)
    supplier_stream = topics.stream(supplier)
    assert await _frame(store_stream) == {"type": "hello"}
    assert await _frame(supplier_stream) == {"type": "hello"}
    try:
        moved = await orders.bulk_transition(
            supplier_context(store, user, supplier), (order_id,), "processing"
        )
        expected = {
            "type": "order.status_changed",
            "order_id": str(order_id),
            "status": "processing",
            "payment": "pending",
        }
        assert await _frame(store_stream) == expected
        assert await _frame(supplier_stream) == expected
    finally:
        await store_stream.aclose()
        await supplier_stream.aclose()
    assert (moved.updated, moved.skipped) == (1, 0)


async def test_an_unwatched_account_still_publishes_without_breaking(
    valkey: Redis,
) -> None:
    topics = OrderTopics(valkey)
    store, supplier, order_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await topics.status_changed(
        OrderStatusChange(
            order_id=order_id,
            store_org_id=store,
            supplier_org_id=supplier,
            status="shipped",
            payment="pending",
        )
    )
    pubsub = valkey.pubsub(ignore_subscribe_messages=True)
    await pubsub.subscribe(account_topic(store))
    try:
        await topics.status_changed(
            OrderStatusChange(
                order_id=order_id,
                store_org_id=store,
                supplier_org_id=supplier,
                status="delivered",
                payment="paid",
            )
        )
        message = None
        for _ in range(5):
            message = await pubsub.get_message(timeout=1)
            if message is not None:
                break
    finally:
        await pubsub.aclose()  # type: ignore[no-untyped-call]
    assert message is not None
    assert b'"status": "delivered"' in message["data"]


async def test_a_sent_draft_announces_each_new_order_to_both_sides(
    db: DatabaseAccess, valkey: Redis
) -> None:
    store, user, offers = await seed(db)
    supplier, product = offers[0]
    topics = OrderTopics(valkey)
    drafts, sender, _ = services(db, topics)
    draft = await drafts.create(store, user)
    added = await drafts.add_items(store, draft.id, [AddLine(supplier, product, 1)])
    store_stream = topics.stream(store)
    supplier_stream = topics.stream(supplier)
    assert await _frame(store_stream) == {"type": "hello"}
    assert await _frame(supplier_stream) == {"type": "hello"}
    try:
        (order,) = await sender.send(store, user, added.id)
        expected = {
            "type": "order.created",
            "order_id": str(order.id),
            "status": "sent",
            "payment": order.payment,
        }
        assert await _frame(store_stream) == expected
        assert await _frame(supplier_stream) == expected
    finally:
        await store_stream.aclose()
        await supplier_stream.aclose()
