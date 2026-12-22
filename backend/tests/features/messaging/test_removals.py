"""Deleting a message for both sides or only from one's own view (ADR 0113)."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.messaging.application.conversation_models import Actor, ConversationQuery
from gorbusha.features.messaging.application.message_changes import MessageChanges
from gorbusha.features.messaging.application.messages import IncomingMessage, MessagePage
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.messaging.bench import Messaging
from tests.features.messaging.test_sync import sides, text
from tests.harness.run_slot import RunSlot


async def seen(messaging: Messaging, actor: Actor, conversation: uuid.UUID) -> list[uuid.UUID]:
    """The messages the account's history shows, oldest first."""
    page = await messaging.messages.history(actor, conversation, MessagePage())
    return [item.id for item in page.items]


async def test_a_batch_takes_own_messages_from_both_and_foreign_ones_from_one_view(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    own = await messaging.messages.send(store, conversation, text("own"))
    foreign = await messaging.messages.send(supplier, conversation, text("foreign"))
    kept = await messaging.messages.send(supplier, conversation, text("kept"))
    messaging.topics.frames.clear()
    messaging.topics.accounts.clear()

    await messaging.messages.delete(store, conversation, [own.id, foreign.id])

    assert await seen(messaging, store, conversation) == [kept.id]
    assert await seen(messaging, supplier, conversation) == [foreign.id, kept.id]
    frames = dict(zip(messaging.topics.accounts, messaging.topics.frames, strict=True))
    assert frames[(store.org_id,)] == ("deleted", (conversation, [own.id, foreign.id], 4))
    assert frames[(supplier.org_id,)] == ("deleted", (conversation, [own.id], 4))


async def test_an_own_message_may_go_only_from_the_own_view(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    sent = await messaging.messages.send(store, conversation, text("a"))
    messaging.topics.accounts.clear()

    await messaging.messages.delete(store, conversation, [sent.id], for_everyone=False)
    await messaging.messages.delete(store, conversation, [sent.id], for_everyone=False)

    assert await seen(messaging, store, conversation) == []
    assert await seen(messaging, supplier, conversation) == [sent.id]
    assert messaging.topics.accounts == [(store.org_id,)]


async def test_a_call_line_is_deleted_like_any_message(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    body: dict[str, object] = {"media": "video", "status": "missed", "duration": 0}
    calls = [
        await messaging.messages.send(
            store, conversation, IncomingMessage(f"call-{index}", MessageKind.CALL, body)
        )
        for index in range(2)
    ]

    await messaging.messages.delete(store, conversation, [calls[0].id])
    await messaging.messages.delete(supplier, conversation, [calls[1].id], single=True)

    assert await seen(messaging, store, conversation) == [calls[1].id]
    assert await seen(messaging, supplier, conversation) == []


async def test_a_colleague_deletes_the_accounts_message_for_both(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    sent = await messaging.messages.send(store, conversation, text("a"))
    colleague = Actor(store.org_id, uuid.uuid4(), AccountKind.STORE)

    await messaging.messages.delete(colleague, conversation, [sent.id])

    assert await seen(messaging, supplier, conversation) == []


async def test_the_list_shows_each_account_its_own_last_message(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    first = await messaging.messages.send(supplier, conversation, text("first"))
    second = await messaging.messages.send(supplier, conversation, text("second"))
    await messaging.messages.pin(supplier, conversation, second.id)

    await messaging.messages.delete(store, conversation, [second.id])
    mine = await messaging.conversations.get(store, conversation)
    theirs = await messaging.conversations.get(supplier, conversation)
    by_removed = await messaging.conversations.list(store, ConversationQuery("second"))
    by_kept = await messaging.conversations.list(store, ConversationQuery("first"))
    await messaging.messages.delete(store, conversation, [first.id])
    emptied = await messaging.conversations.get(store, conversation)

    assert mine.last_message is not None
    assert (mine.last_message.text, mine.last_message.seq) == ("first", 1)
    assert (mine.counterpart.unread, mine.pinned_message_ids, mine.pinned_message_id) == (
        1,
        (),
        None,
    )
    assert theirs.last_message is not None
    assert theirs.last_message.text == "second"
    assert theirs.pinned_message_ids == (second.id,)
    assert (len(by_removed), len(by_kept)) == (0, 1)
    assert (emptied.last_message, emptied.counterpart.unread) == (None, 0)


async def test_a_removed_message_does_not_come_back_with_an_edit(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    sent = await messaging.messages.send(supplier, conversation, text("a"))
    await messaging.messages.delete(store, conversation, [sent.id])
    messaging.topics.accounts.clear()

    await messaging.messages.edit(supplier, conversation, sent.id, "b")

    feed = MessageChanges(messaging.parts)
    whole = await feed.after(store, conversation, 1, 100)
    later = await feed.after(store, conversation, 2, 100)
    other = await feed.after(supplier, conversation, 1, 100)
    assert messaging.topics.accounts == [(supplier.org_id,)]
    assert (whole.items, whole.deleted, whole.revision) == ((), (sent.id,), 3)
    assert (later.items, later.deleted, later.revision) == ((), (), 3)
    assert ([item.id for item in other.items], other.deleted) == ([sent.id], ())


async def test_a_removed_message_takes_no_action(messaging: Messaging, run_slot: RunSlot) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    sent = await messaging.messages.send(supplier, conversation, text("a"))
    await messaging.messages.delete(store, conversation, [sent.id])

    with pytest.raises(AppError) as reacted:
        await messaging.messages.react(store, conversation, sent.id, "👍")
    with pytest.raises(AppError) as again:
        await messaging.messages.delete(store, conversation, [sent.id], single=True)

    assert reacted.value.code == again.value.code == "message_not_found"
