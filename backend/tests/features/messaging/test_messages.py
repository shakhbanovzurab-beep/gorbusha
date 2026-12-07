"""Sending, reading and acting on messages (G4.2)."""

import asyncio
import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.messages import (
    IncomingMessage,
    MessagePage,
)
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.messaging.infrastructure.records import Conversation
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.messaging.bench import Messaging
from tests.harness.connections import fetch_rows
from tests.harness.run_slot import RunSlot


def store(org: uuid.UUID, user: uuid.UUID) -> Actor:
    return Actor(Home.RU, org, user, AccountKind.STORE)


def supplier(org: uuid.UUID, user: uuid.UUID) -> Actor:
    return Actor(Home.RU, org, user, AccountKind.SUPPLIER)


def text(client_id: str, value: str = "Здравствуйте") -> IncomingMessage:
    return IncomingMessage(client_id, MessageKind.TEXT, {"text": value})


async def seeded(
    messaging: Messaging,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    store_org = messaging.accounts.add("Техномир", AccountKind.STORE, "+7 495 1")
    supplier_org = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER, "+7 812 2")
    store_user, supplier_user = uuid.uuid4(), uuid.uuid4()
    messaging.profiles.names_by_id[store_user] = "Анна"
    messaging.profiles.names_by_id[supplier_user] = "Ирина"
    conversation = await messaging.conversation(store_org, supplier_org, store_user)
    return store_org, supplier_org, store_user, conversation


async def test_a_send_is_gapless_and_a_retried_client_id_returns_one_message(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    store_org, _, store_user, conversation = await seeded(messaging)
    actor = store(store_org, store_user)

    first = await messaging.messages.send(actor, conversation, text("c-1"))
    retried = await messaging.messages.send(actor, conversation, text("c-1"))
    second = await messaging.messages.send(actor, conversation, text("c-2", "Ещё"))

    page = await messaging.messages.history(actor, conversation, MessagePage())
    events = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT event_type FROM outbox_messages WHERE event_type = %s",
        ("messaging.message.sent",),
    )

    assert (first.seq, second.seq, retried.id) == (1, 2, first.id)
    assert [message.seq for message in page.items] == [1, 2]
    assert len(events) == 2


async def test_two_sends_in_parallel_take_two_numbers(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org, _, store_user, conversation = await seeded(messaging)
    actor = store(store_org, store_user)

    sent = await asyncio.gather(
        messaging.messages.send(actor, conversation, text("p-1")),
        messaging.messages.send(actor, conversation, text("p-2")),
    )

    assert sorted(message.seq for message in sent) == [1, 2]


async def test_both_sides_read_and_a_foreign_conversation_is_404(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org, supplier_org, store_user, conversation = await seeded(messaging)
    supplier_user = uuid.uuid4()
    messaging.profiles.names_by_id[supplier_user] = "Ирина"

    await messaging.messages.send(supplier(supplier_org, supplier_user), conversation, text("s-1"))
    store_page = await messaging.messages.history(
        store(store_org, store_user), conversation, MessagePage()
    )
    supplier_page = await messaging.messages.history(
        supplier(supplier_org, supplier_user), conversation, MessagePage()
    )

    with pytest.raises(AppError) as raised:
        await messaging.messages.history(
            store(uuid.uuid4(), store_user), conversation, MessagePage()
        )

    assert [message.body for message in store_page.items] == [{"text": "Здравствуйте"}]
    assert store_page.items[0].sender_name == "Ирина"
    assert store_page.items[0].from_me is False
    assert supplier_page.items[0].from_me is True
    assert raised.value.code == "conversation_not_found"


async def test_a_read_receipt_reaches_the_sender(messaging: Messaging, run_slot: RunSlot) -> None:
    del run_slot
    store_org, supplier_org, store_user, conversation = await seeded(messaging)
    supplier_user = uuid.uuid4()
    sent = await messaging.messages.send(
        supplier(supplier_org, supplier_user), conversation, text("s-1")
    )
    unread = await messaging.messages.history(
        store(store_org, store_user), conversation, MessagePage()
    )
    await messaging.conversations.read(store(store_org, store_user), conversation, sent.seq)
    read = await messaging.messages.history(
        supplier(supplier_org, supplier_user), conversation, MessagePage()
    )

    assert unread.items[0].read is False
    assert read.items[0].read is True


async def test_a_block_refuses_a_send_until_it_is_lifted(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org, supplier_org, store_user, conversation = await seeded(messaging)
    supplier_user = uuid.uuid4()

    await messaging.conversations.block(store(store_org, store_user), conversation, blocked=True)
    with pytest.raises(AppError) as raised:
        await messaging.messages.send(
            supplier(supplier_org, supplier_user), conversation, text("s-1")
        )
    await messaging.conversations.block(store(store_org, store_user), conversation, blocked=False)
    sent = await messaging.messages.send(
        supplier(supplier_org, supplier_user), conversation, text("s-1")
    )

    assert raised.value.code == "conversation_blocked"
    assert sent.seq == 1


async def test_edit_delete_reaction_and_pin(messaging: Messaging, run_slot: RunSlot) -> None:
    del run_slot
    store_org, _, store_user, conversation = await seeded(messaging)
    actor = store(store_org, store_user)
    sent = await messaging.messages.send(actor, conversation, text("c-1", "Старое"))

    edited = await messaging.messages.edit(actor, conversation, sent.id, "Новое")
    reacted = await messaging.messages.react(actor, conversation, sent.id, "👍")
    pinned = await messaging.messages.pin(actor, conversation, sent.id)
    facts = await messaging.conversations.get(actor, conversation)
    await messaging.messages.delete(actor, conversation, [sent.id], single=True)
    gone = await messaging.messages.history(actor, conversation, MessagePage())

    assert (edited.body, edited.edited_at is not None) == ({"text": "Новое"}, True)
    assert reacted.reactions == {"👍": 1}
    assert reacted.my_reaction == "👍"
    assert (pinned, facts.pinned_message_id, facts.pinned_message_ids) == (
        (sent.id,),
        sent.id,
        (sent.id,),
    )
    assert gone.items == ()


async def test_a_foreign_message_cannot_be_edited_or_deleted(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org, supplier_org, store_user, conversation = await seeded(messaging)
    sent = await messaging.messages.send(store(store_org, store_user), conversation, text("c-1"))
    other = supplier(supplier_org, uuid.uuid4())

    with pytest.raises(AppError) as edited:
        await messaging.messages.edit(other, conversation, sent.id, "Чужое")
    with pytest.raises(AppError) as deleted:
        await messaging.messages.delete(other, conversation, [sent.id], single=True)

    assert edited.value.code == "message_not_found"
    assert deleted.value.code == "message_not_found"


async def test_history_pages_backwards_and_forwards(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org, _, store_user, conversation = await seeded(messaging)
    actor = store(store_org, store_user)
    for index in range(5):
        await messaging.messages.send(actor, conversation, text(f"c-{index}", f"m{index}"))

    newest = await messaging.messages.history(actor, conversation, MessagePage(limit=2))
    older = await messaging.messages.history(
        actor, conversation, MessagePage(before_seq=int(newest.next_cursor or 0), limit=2)
    )
    newer = await messaging.messages.history(
        actor, conversation, MessagePage(after_seq=older.items[-1].seq, limit=2)
    )

    assert [message.seq for message in newest.items] == [4, 5]
    assert [message.seq for message in older.items] == [2, 3]
    assert [message.seq for message in newer.items] == [4, 5]


async def test_a_stale_counter_still_takes_the_next_free_number(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org, _, store_user, conversation = await seeded(messaging)
    actor = store(store_org, store_user)
    await messaging.messages.send(actor, conversation, text("s-1"))
    async with messaging.homes.transactions.begin(
        TenancyScope(Home.RU, store_user, store_org)
    ) as session:
        row = await session.get(Conversation, conversation)
        assert row is not None
        row.last_seq = 0

    sent = await messaging.messages.send(actor, conversation, text("s-2"))

    assert sent.seq == 2


async def test_pins_keep_their_order_and_do_not_duplicate(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org, _, store_user, conversation = await seeded(messaging)
    actor = store(store_org, store_user)
    first = await messaging.messages.send(actor, conversation, text("c-1", "Первый"))
    second = await messaging.messages.send(actor, conversation, text("c-2", "Второй"))

    one = await messaging.messages.pin(actor, conversation, first.id)
    two = await messaging.messages.pin(actor, conversation, second.id)
    again = await messaging.messages.pin(actor, conversation, first.id)
    facts = await messaging.conversations.get(actor, conversation)
    listed = await messaging.messages.pinned(actor, conversation)

    assert (one, two) == ((first.id,), (first.id, second.id))
    assert again == (second.id,)
    assert facts.pinned_message_ids == (second.id,)
    assert [item.id for item in listed] == [second.id]
