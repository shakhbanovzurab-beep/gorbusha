"""The server's call registry: one answer, one outcome, one line in the thread (ADR 0112)."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio
from redis.asyncio import Redis
from sqlalchemy import update

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.calls import Calls
from gorbusha.features.messaging.application.conversation_models import Actor, Parties
from gorbusha.features.messaging.application.messages import MessagePage
from gorbusha.features.messaging.infrastructure.call_records import ConversationCall
from gorbusha.features.messaging.infrastructure.call_signals import CallSignals
from tests.features.messaging.bench import Messaging
from tests.features.messaging.test_sync import sides, text
from tests.harness.database_access import ProcessShape, open_database_access, slot_url
from tests.harness.run_slot import RunSlot


@dataclass(frozen=True, slots=True)
class CallBench:
    """A conversation's two people and the call service, with the sweep role of a worker."""

    messaging: Messaging
    calls: Calls
    store: Actor
    supplier: Actor
    conversation: uuid.UUID
    parties: Parties

    def frame(self, kind: str, call_id: uuid.UUID, **more: object) -> dict[str, Any]:
        ids = {"conversation_id": str(self.conversation), "call_id": str(call_id)}
        return {"type": kind, **ids, **more}

    async def ring(self, caller: Actor, call_id: uuid.UUID, media: str = "audio") -> None:
        frame = self.frame("call.invite", call_id, media=media, sdp="offer")
        await self.calls.invite(caller, self.parties, (self.conversation, call_id), frame)

    async def answer(self, actor: Actor, call_id: uuid.UUID, device: str) -> None:
        frame = self.frame("call.answer", call_id, device=device)
        await self.calls.answer(actor, self.parties, call_id, frame)

    async def end(self, actor: Actor, call_id: uuid.UUID) -> None:
        await self.calls.hang_up(actor, self.parties, self.frame("call.end", call_id))

    async def lines(self) -> list[tuple[uuid.UUID, dict[str, Any]]]:
        page = await self.messaging.messages.history(self.store, self.conversation, MessagePage())
        return [(item.sender_org_id, item.body) for item in page.items if item.kind == "call"]

    async def shift(self, call_id: uuid.UUID, **values: datetime) -> None:
        scope = TenancyScope(self.store.user_id, self.store.org_id)
        async with self.messaging.db.transactions.begin(scope) as session:
            await session.execute(
                update(ConversationCall).where(ConversationCall.id == call_id).values(**values)
            )


@pytest_asyncio.fixture
async def call_bench(
    messaging: Messaging, valkey: Redis, run_slot: RunSlot
) -> AsyncIterator[CallBench]:
    """Calls over a worker's database access: the sweep needs the sweep role."""
    store, supplier, conversation = await sides(messaging)
    parties = Parties(store.org_id, supplier.org_id, "Техномир", "Поставщик")
    shape = ProcessShape(role=ProcessRole.WORKERS)
    async with open_database_access(slot_url(run_slot), shape) as workers:
        await workers.gate.verify_at_start()
        parts = messaging.parts.__class__(
            workers.transactions,
            messaging.ports,
            messaging.parts.outbox,
            messaging.parts.topics,
            messaging.seal,
        )
        calls = Calls(parts, messaging.messages, messaging.conversations, CallSignals(valkey))
        yield CallBench(messaging, calls, store, supplier, conversation, parties)


async def test_the_first_device_to_answer_wins_and_the_call_leaves_one_line(
    call_bench: CallBench,
) -> None:
    call_id = uuid.uuid4()
    await call_bench.ring(call_bench.store, call_id, "video")
    await call_bench.answer(call_bench.supplier, call_id, "phone")
    await call_bench.answer(call_bench.supplier, call_id, "phone")
    with pytest.raises(AppError) as second:
        await call_bench.answer(call_bench.supplier, call_id, "laptop")
    began = datetime.now(UTC) - timedelta(seconds=75)
    await call_bench.shift(call_id, answered_at=began)
    await call_bench.end(call_bench.supplier, call_id)
    await call_bench.end(call_bench.store, call_id)

    [(sender, body)] = await call_bench.lines()
    ends = [
        frame
        for kind, frame in call_bench.messaging.topics.frames
        if kind == "call" and isinstance(frame, dict) and frame["type"] == "call.end"
    ]
    listed = await call_bench.messaging.conversations.get(
        call_bench.supplier, call_bench.conversation
    )
    assert second.value.code == "call_taken"
    assert sender == call_bench.store.org_id
    assert (body["media"], body["status"]) == ("video", "ended")
    assert 75 <= body["duration"] <= 80
    assert [(item["outcome"], item["duration"]) for item in ends] == [("ended", body["duration"])]
    # Ответивший знает о звонке: строка о нём не становится непрочитанной.
    assert listed.counterpart.unread == 0
    phases = [alert.phase for alert in call_bench.messaging.alerts.raised]
    assert phases == ["ringing", "over", "over", "over"]


@pytest.mark.parametrize(("by_caller", "status"), [(True, "missed"), (False, "declined")])
async def test_hanging_up_before_an_answer_is_missed_or_declined(
    call_bench: CallBench, *, by_caller: bool, status: str
) -> None:
    call_id = uuid.uuid4()
    await call_bench.ring(call_bench.store, call_id)
    await call_bench.end(call_bench.store if by_caller else call_bench.supplier, call_id)
    with pytest.raises(AppError) as late:
        await call_bench.answer(call_bench.supplier, call_id, "phone")

    [(sender, body)] = await call_bench.lines()
    assert (sender, body["status"], body["duration"]) == (call_bench.store.org_id, status, 0)
    assert late.value.code == "call_over"


async def test_an_unanswered_call_is_missed_by_the_sweep_even_if_the_caller_vanished(
    call_bench: CallBench,
) -> None:
    call_id = uuid.uuid4()
    await call_bench.ring(call_bench.store, call_id)
    early = await call_bench.calls.sweep()
    await call_bench.shift(call_id, deadline_at=datetime.now(UTC) - timedelta(seconds=1))
    ended = await call_bench.calls.sweep()
    again = await call_bench.calls.sweep()

    [(_, body)] = await call_bench.lines()
    alert = call_bench.messaging.alerts.raised[-1]
    assert (early, ended, again) == (0, 1, 0)
    assert body["status"] == "missed"
    assert (alert.phase, alert.caller_name) == ("missed", "Техномир")
    assert (alert.recipient_org_id, alert.recipient_panel) == (
        call_bench.supplier.org_id,
        "dashboard",
    )


async def test_a_silent_call_ends_when_it_was_last_alive(call_bench: CallBench) -> None:
    call_id = uuid.uuid4()
    await call_bench.ring(call_bench.store, call_id)
    await call_bench.answer(call_bench.supplier, call_id, "phone")
    now = datetime.now(UTC)
    await call_bench.shift(
        call_id,
        answered_at=now - timedelta(seconds=300),
        deadline_at=now - timedelta(seconds=10),
    )
    await call_bench.calls.sweep()

    [(_, body)] = await call_bench.lines()
    assert (body["status"], body["duration"]) == ("ended", 200)


async def test_a_line_lost_with_its_process_is_written_once_by_the_sweep(
    call_bench: CallBench,
) -> None:
    call_id = uuid.uuid4()
    await call_bench.ring(call_bench.store, call_id)
    await call_bench.end(call_bench.store, call_id)
    # Как будто процесс упал после закрытия звонка и до отметки «строка записана».
    await call_bench.shift(call_id, deadline_at=datetime.now(UTC) - timedelta(seconds=1))
    assert await call_bench.calls.sweep() == 1
    assert len(await call_bench.lines()) == 1


async def test_two_sides_calling_at_once_make_one_call(call_bench: CallBench) -> None:
    first, second, third = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await call_bench.ring(call_bench.store, first)
    with pytest.raises(AppError) as crossed:
        await call_bench.ring(call_bench.supplier, second)
    # Вкладку звонящего перезагрузили: новый вызов закрывает её старый, а не ждёт его конца.
    await call_bench.ring(call_bench.store, third)

    assert crossed.value.code == "call_crossed"
    assert [body["status"] for _, body in await call_bench.lines()] == ["missed"]


async def test_a_device_that_connects_late_hears_the_ringing_call(call_bench: CallBench) -> None:
    call_id = uuid.uuid4()
    await call_bench.ring(call_bench.store, call_id)
    ice = call_bench.frame("call.ice", call_id, candidate={"candidate": "c"})
    await call_bench.calls.candidate(call_bench.parties, ice)

    heard = await call_bench.calls.waiting(call_bench.supplier)
    own = await call_bench.calls.waiting(call_bench.store)
    await call_bench.answer(call_bench.supplier, call_id, "phone")
    await call_bench.calls.candidate(call_bench.parties, ice)
    after = await call_bench.calls.waiting(call_bench.supplier)

    assert [frame["type"] for frame in heard] == ["call.invite", "call.ice"]
    assert heard[0]["sdp"] == "offer"
    assert (own, after) == ([], [])


async def test_a_blocked_conversation_does_not_ring(call_bench: CallBench) -> None:
    messaging = call_bench.messaging
    await messaging.messages.send(call_bench.store, call_bench.conversation, text("a"))
    await messaging.conversations.block(call_bench.supplier, call_bench.conversation, blocked=True)
    with pytest.raises(AppError) as refused:
        await call_bench.ring(call_bench.store, uuid.uuid4())
    assert refused.value.code == "conversation_blocked"
    assert messaging.alerts.raised == []
