"""Push delivery workers, retries, expired endpoints, event consumers and fanout."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest_asyncio
from prometheus_client import CollectorRegistry
from sqlalchemy import select, update

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.subscriptions import ReceivedEvent
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.notifications.application.delivery import PushDelivery
from gorbusha.features.notifications.application.fanout import Fanout
from gorbusha.features.notifications.application.payloads import FanoutPayload
from gorbusha.features.notifications.channels.subscriptions import (
    subscriptions as consumers,
)
from gorbusha.features.notifications.domain.categories import NotificationCategory
from gorbusha.features.notifications.domain.delivery import OutcomeKind, PushOutcome
from gorbusha.features.notifications.infrastructure.metrics import NotificationMetrics
from gorbusha.features.notifications.infrastructure.records import (
    PushDeliveryRecord,
    PushSubscriptionRecord,
)
from gorbusha.features.support.contracts import SupportReplied
from gorbusha.features.workspaces.domain.accounts import AccountKind
from tests.features.notifications.bench import (
    NotificationsBench,
    bearer,
    notifications_bench,
    subscription_payload,
)
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot

__all__ = ["notifications_bench"]


class NoTasks:
    """A task sender unused by these tests."""

    async def send(self, task: object, payload: object) -> str:
        raise AssertionError(f"unexpected task {task} {payload}")


@pytest_asyncio.fixture
async def workers(run_slot: RunSlot) -> AsyncIterator[DatabaseAccess]:
    """A worker's database access with the sweep role allowed."""
    async with open_database_access(
        slot_url(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as access:
        await access.gate.verify_at_start()
        yield access


def worker_delivery(workers: DatabaseAccess, bench: NotificationsBench) -> PushDelivery:
    return PushDelivery(
        workers.transactions,
        bench.sealer,
        bench.gateway,
        NotificationMetrics(CollectorRegistry()),
    )


async def delivery_row(
    transactions: Transactions, user_id: uuid.UUID, delivery_id: uuid.UUID
) -> PushDeliveryRecord | None:
    async with transactions.begin(TenancyScope(user_id), read_only=True) as session:
        return await session.get(PushDeliveryRecord, delivery_id)


async def enqueue_test(bench: NotificationsBench, person: uuid.UUID) -> None:
    answer = await bench.http.post("/v1/notifications/test", headers=bearer(person))
    assert answer.status_code == 200


async def test_claim_send_marks_sent_and_a_repeat_task_sends_nothing(
    notifications_bench: NotificationsBench, workers: DatabaseAccess
) -> None:
    bench = notifications_bench
    person = uuid.uuid4()
    await bench.http.post(
        "/v1/notifications/subscriptions",
        json=subscription_payload(),
        headers=bearer(person),
    )
    await enqueue_test(bench, person)
    delivery = worker_delivery(workers, bench)

    claimed = await delivery.claim()
    assert len(claimed) == 1
    await delivery.send(claimed[0].delivery_id, TenancyScope(person))
    await delivery.send(claimed[0].delivery_id, TenancyScope(person))

    row = await delivery_row(bench.transactions, person, claimed[0].delivery_id)
    assert row is not None
    assert (row.status, row.attempts, row.last_status) == ("sent", 1, 201)
    assert row.finished_at is not None
    assert len(bench.gateway.calls) == 1
    assert "/app/dashboard" in bench.gateway.calls[0][1]
    assert await delivery.claim() == ()


async def test_an_expired_subscription_is_disabled_and_its_queue_dropped(
    notifications_bench: NotificationsBench, workers: DatabaseAccess
) -> None:
    bench = notifications_bench
    person = uuid.uuid4()
    await bench.http.post(
        "/v1/notifications/subscriptions",
        json=subscription_payload(),
        headers=bearer(person),
    )
    await enqueue_test(bench, person)
    await enqueue_test(bench, person)
    bench.gateway.outcomes.append(PushOutcome(OutcomeKind.EXPIRED, 410, "http_410"))
    delivery = worker_delivery(workers, bench)

    first = await delivery.claim()
    await delivery.send(first[0].delivery_id, TenancyScope(person))

    async with bench.transactions.begin(TenancyScope(person), read_only=True) as session:
        rows = list(await session.scalars(select(PushDeliveryRecord)))
        subscription = await session.scalar(select(PushSubscriptionRecord))
    assert len(rows) == 1
    assert (rows[0].status, rows[0].last_error_code) == ("expired", "http_410")
    assert subscription is not None
    assert (subscription.disabled_at is not None, subscription.disabled_reason) == (True, "gone")
    assert await delivery.claim() == ()


async def test_transient_failure_requeues_then_succeeds_and_exhausts(
    notifications_bench: NotificationsBench, workers: DatabaseAccess
) -> None:
    bench = notifications_bench
    person = uuid.uuid4()
    await bench.http.post(
        "/v1/notifications/subscriptions",
        json=subscription_payload(),
        headers=bearer(person),
    )
    await enqueue_test(bench, person)
    delivery = worker_delivery(workers, bench)
    bench.gateway.outcomes.extend(PushOutcome(OutcomeKind.RETRY, 503, "http_5xx") for _ in range(8))
    [claimed] = await delivery.claim()
    await delivery.send(claimed.delivery_id, TenancyScope(person))
    retried = await delivery_row(bench.transactions, person, claimed.delivery_id)
    assert retried is not None
    assert (retried.status, retried.attempts, retried.last_error_code) == (
        "queued",
        1,
        "http_5xx",
    )
    assert retried.run_at > datetime.now(UTC)
    for _ in range(7):
        await _due_now(bench.transactions, person, claimed.delivery_id)
        [claimed] = await delivery.claim()
        await delivery.send(claimed.delivery_id, TenancyScope(person))
    failed = await delivery_row(bench.transactions, person, claimed.delivery_id)
    assert failed is not None
    assert (failed.status, failed.attempts, failed.finished_at is not None) == (
        "failed",
        8,
        True,
    )


async def _due_now(transactions: Transactions, user_id: uuid.UUID, delivery_id: uuid.UUID) -> None:
    async with transactions.begin(TenancyScope(user_id)) as session:
        await session.execute(
            update(PushDeliveryRecord)
            .where(PushDeliveryRecord.id == delivery_id)
            .values(run_at=datetime.now(UTC) - timedelta(seconds=1))
        )


async def test_support_reply_notifies_the_opener_in_their_panel_and_language(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    opener, account = uuid.uuid4(), uuid.uuid4()
    bench.profiles.languages[opener] = "ru"
    bench.accounts.members_of[account] = [opener]
    bench.accounts.account_kinds[account] = AccountKind.STORE
    await bench.http.post(
        "/v1/notifications/subscriptions",
        json=subscription_payload(),
        headers=bearer(opener),
    )
    event = SupportReplied(
        ticket_id=uuid.uuid4(),
        account_id=account,
        number=42,
        author="support",
        opened_by=opener,
    )
    received = ReceivedEvent(event, uuid.uuid4(), 1, datetime.now(UTC), TenancyScope(opener))
    [consumer] = [
        item
        for item in consumers(bench.queue, cast("TaskSender", NoTasks()), bench.ports)
        if item.event is SupportReplied
    ]
    for _ in range(2):
        async with bench.transactions.begin(TenancyScope(opener)) as session:
            await consumer.handle(session, received)
    async with bench.transactions.begin(TenancyScope(opener), read_only=True) as session:
        rows = list(await session.scalars(select(PushDeliveryRecord)))
    assert len(rows) == 1
    assert rows[0].category == "support"
    assert rows[0].url == "/store/support"
    assert rows[0].body == "В обращении #42 новый ответ."


async def test_fanout_reaches_account_members_once_and_honors_preferences(
    notifications_bench: NotificationsBench, workers: DatabaseAccess
) -> None:
    bench = notifications_bench
    first, second, org = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    bench.accounts.members_of[org] = [first, second]
    for person in (first, second):
        await bench.http.post(
            "/v1/notifications/subscriptions",
            json=subscription_payload(),
            headers=bearer(person),
        )
    await bench.http.patch(
        "/v1/notifications/settings", json={"orders": False}, headers=bearer(second)
    )
    fanout = Fanout(workers.transactions, bench.ports, bench.queue)
    payload = FanoutPayload(
        org_id=org,
        recipient_org_id=org,
        target_panel="store",
        category=NotificationCategory.ORDERS,
        dedupe_key="orders.status:event-1",
        status="delivered",
    )
    queued = await fanout.run(payload)
    repeated = await fanout.run(payload)
    assert queued == 1
    assert repeated == 0
    async with bench.transactions.begin(TenancyScope(first), read_only=True) as session:
        [row] = list(await session.scalars(select(PushDeliveryRecord)))
    assert row.url == "/store/orders"
    assert row.category == "orders"
    assert "delivered" in row.body
    async with bench.transactions.begin(TenancyScope(second), read_only=True) as session:
        assert list(await session.scalars(select(PushDeliveryRecord))) == []
