"""Pushes about calls and messages: what each device gets and until when (ADR 0112)."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import pytest
from pydantic import BaseModel

from gorbusha.core.events.subscriptions import ReceivedEvent
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.messaging.contracts import MessageSent
from gorbusha.features.messaging.contracts.call_alerts import CallAlert, CallPhase
from gorbusha.features.notifications.application.call_push import CallPush
from gorbusha.features.notifications.application.fanout import Fanout
from gorbusha.features.notifications.application.payloads import CallPushPayload, FanoutPayload
from gorbusha.features.notifications.channels.subscriptions import subscriptions
from tests.features.notifications.bench import (
    NotificationsBench,
    bearer,
    notifications_bench,
    subscription_payload,
)
from tests.features.notifications.test_delivery import delivery_row, worker_delivery
from tests.harness.database_access import DatabaseAccess

__all__ = ["notifications_bench"]


class Queue:
    """The tasks sent, or a queue that is down."""

    def __init__(self, *, down: bool = False) -> None:
        self.down = down
        self.sent: list[Any] = []

    async def send(self, task: object, payload: BaseModel) -> str:
        del task
        if self.down:
            raise TaskQueueUnavailableError(TaskQueue.CRITICAL)
        self.sent.append(payload)
        return "task"


async def subscriber(
    bench: NotificationsBench, language: str = "ru"
) -> tuple[uuid.UUID, uuid.UUID]:
    """An account with one person and one device."""
    org, person = uuid.uuid4(), uuid.uuid4()
    bench.accounts.members_of[org] = [person]
    bench.profiles.languages[person] = language
    await bench.http.post(
        "/v1/notifications/subscriptions", json=subscription_payload(), headers=bearer(person)
    )
    return org, person


def alert(
    org: uuid.UUID, phase: CallPhase, call_id: uuid.UUID, name: str = "Техномир"
) -> CallAlert:
    return CallAlert(
        call_id=call_id,
        conversation_id=uuid.UUID(int=5),
        recipient_org_id=org,
        recipient_panel="dashboard",
        caller_name=name,
        media="video",
        phase=phase,
        expires_at=datetime.now(UTC) + timedelta(seconds=60),
    )


async def test_the_phases_of_a_call_share_one_card_on_the_device(
    notifications_bench: NotificationsBench, workers: DatabaseAccess
) -> None:
    bench, call_id = notifications_bench, uuid.uuid4()
    org, person = await subscriber(bench)
    queue = Queue()
    calls = CallPush(queue, Fanout(workers.transactions, bench.ports, bench.queue))  # type: ignore[arg-type]  # очередь-дублёр
    delivery = worker_delivery(workers, bench)
    for phase in ("ringing", "missed"):
        await calls.notify(alert(org, phase, call_id, "Т" * 400))
        payload = CallPushPayload.model_validate(queue.sent[-1].model_dump())
        assert await calls.run(payload) == 1
        assert await calls.run(payload) == 0
        for claimed in await delivery.claim():
            await delivery.send(claimed.delivery_id, TenancyScope(person))

    ringing, missed = [json.loads(payload) for _, payload in bench.gateway.calls]
    ring_options, missed_options = bench.gateway.options
    chat = f"/app/messages?chat={uuid.UUID(int=5)}"
    assert ringing["tag"] == missed["tag"] == f"call:{call_id}"
    assert (ringing["category"], ringing["call"]["phase"]) == ("calls", "ringing")
    assert datetime.fromisoformat(ringing["call"]["expires_at"]) > datetime.now(UTC)
    assert ringing["url"] == f"{chat}&call={call_id}"
    assert (missed["call"]["phase"], missed["url"]) == ("missed", chat)
    assert ringing["body"] != missed["body"]
    assert ring_options.urgency == "high"
    assert 0 < ring_options.ttl_seconds <= 60 < missed_options.ttl_seconds


async def test_a_ring_that_missed_its_minute_is_never_sent(
    notifications_bench: NotificationsBench, workers: DatabaseAccess
) -> None:
    bench = notifications_bench
    org, person = await subscriber(bench)
    calls = CallPush(Queue(), Fanout(workers.transactions, bench.ports, bench.queue))  # type: ignore[arg-type]  # очередь-дублёр
    fields = {
        "org_id": org,
        "recipient_org_id": org,
        "target_panel": "dashboard",
        "call_id": uuid.uuid4(),
        "conversation_id": uuid.uuid4(),
        "caller_name": "Техномир",
        "media": "audio",
        "phase": "ringing",
    }
    soon = datetime.now(UTC) + timedelta(milliseconds=300)
    queued = await calls.run(CallPushPayload.model_validate({**fields, "expires_at": soon}))
    delivery = worker_delivery(workers, bench)
    [claimed] = await delivery.claim()
    while datetime.now(UTC) < soon:
        await delivery.claim()
    await delivery.send(claimed.delivery_id, TenancyScope(person))
    late = await calls.run(CallPushPayload.model_validate({**fields, "expires_at": soon}))

    row = await delivery_row(bench.transactions, person, claimed.delivery_id)
    assert (queued, late) == (1, 0)
    assert row is not None
    assert (row.status, row.last_error_code) == ("failed", "too_late")
    assert bench.gateway.calls == []


async def test_calls_switched_off_and_a_queue_that_is_down_cost_only_the_push(
    notifications_bench: NotificationsBench, workers: DatabaseAccess
) -> None:
    bench = notifications_bench
    org, person = await subscriber(bench)
    await bench.http.patch(
        "/v1/notifications/settings", json={"calls": False}, headers=bearer(person)
    )
    queue = Queue()
    fanout = Fanout(workers.transactions, bench.ports, bench.queue)
    calls = CallPush(queue, fanout)  # type: ignore[arg-type]  # очередь-дублёр
    await calls.notify(alert(org, "ringing", uuid.uuid4()))
    assert await calls.run(queue.sent[0]) == 0
    await CallPush(Queue(down=True), fanout).notify(  # type: ignore[arg-type]  # очередь-дублёр
        alert(org, "ringing", uuid.uuid4())
    )


@pytest.mark.parametrize(("kind", "pushes"), [("text", 1), ("call", 0)])
async def test_a_message_push_names_the_company_and_opens_its_chat(
    notifications_bench: NotificationsBench,
    workers: DatabaseAccess,
    kind: Literal["text"],
    pushes: int,
) -> None:
    bench = notifications_bench
    org, person = await subscriber(bench)
    sender_org, conversation = uuid.uuid4(), uuid.uuid4()
    bench.accounts.names[sender_org] = "Техномир"
    event = MessageSent(
        conversation_id=conversation,
        message_id=uuid.uuid4(),
        seq=1,
        store_org_id=sender_org,
        supplier_org_id=org,
        sender_org_id=sender_org,
        sender_user_id=uuid.uuid4(),
        kind=kind,
        sent_at=datetime.now(UTC),
    )
    queue = Queue()
    [consumer] = [
        item
        for item in subscriptions(bench.queue, queue, bench.ports)  # type: ignore[arg-type]  # очередь-дублёр
        if item.event is MessageSent
    ]
    async with bench.transactions.begin(TenancyScope()) as session:
        received = ReceivedEvent(event, uuid.uuid4(), 1, datetime.now(UTC), TenancyScope())
        await consumer.handle(session, received)
    assert len(queue.sent) == pushes
    delivery = worker_delivery(workers, bench)
    for payload in queue.sent:
        assert isinstance(payload, FanoutPayload)
        await Fanout(workers.transactions, bench.ports, bench.queue).run(payload)
        for claimed in await delivery.claim():
            await delivery.send(claimed.delivery_id, TenancyScope(person))
        push = json.loads(bench.gateway.calls[0][1])
        assert push["title"] == "Техномир"
        assert push["tag"] == f"message:{conversation}"
        assert push["url"] == f"/app/messages?chat={conversation}"
