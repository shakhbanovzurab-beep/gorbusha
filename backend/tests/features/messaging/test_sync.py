"""Revisions, the change feed, receipts and the list's pages (ADR 0112)."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.conversation_models import Actor, ConversationQuery
from gorbusha.features.messaging.application.message_changes import MessageChanges
from gorbusha.features.messaging.application.messages import IncomingMessage, MessagePage
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.messaging.infrastructure.records import Conversation
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.messaging.bench import Messaging
from tests.harness.run_slot import RunSlot


async def sides(messaging: Messaging) -> tuple[Actor, Actor, uuid.UUID]:
    """A store's person, a supplier's person and their conversation."""
    store_org = messaging.accounts.add("Техномир", AccountKind.STORE)
    supplier_org = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER)
    store = Actor(store_org, uuid.uuid4(), AccountKind.STORE)
    supplier = Actor(supplier_org, uuid.uuid4(), AccountKind.SUPPLIER)
    conversation = await messaging.conversation(store_org, supplier_org, store.user_id)
    return store, supplier, conversation


def text(client_id: str) -> IncomingMessage:
    return IncomingMessage(client_id, MessageKind.TEXT, {"text": client_id})


async def test_the_feed_returns_edits_reactions_and_deletions_made_while_away(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    first, second, third = [
        await messaging.messages.send(store, conversation, text(name)) for name in ("a", "b", "c")
    ]
    seen = (await messaging.messages.history(supplier, conversation, MessagePage())).revision

    await messaging.messages.edit(store, conversation, first.id, "a2")
    await messaging.messages.react(store, conversation, second.id, "👍")
    await messaging.messages.delete(store, conversation, [third.id])
    fourth = await messaging.messages.send(store, conversation, text("d"))

    changes = MessageChanges(messaging.parts)
    found = await changes.after(supplier, conversation, seen, 100)
    nothing = await changes.after(supplier, conversation, found.revision, 100)

    assert seen == 3
    assert [item.id for item in found.items] == [first.id, second.id, fourth.id]
    assert found.items[0].body == {"text": "a2"}
    assert found.deleted == (third.id,)
    assert (found.revision, found.more) == (7, False)
    assert (nothing.items, nothing.deleted, nothing.revision) == ((), (), 7)


async def test_a_batch_deletion_is_one_revision_and_no_page_splits_it(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    sent = [await messaging.messages.send(store, conversation, text(f"m{n}")) for n in range(5)]
    await messaging.messages.delete(store, conversation, [item.id for item in sent[:3]])
    await messaging.messages.edit(store, conversation, sent[4].id, "last")

    changes = MessageChanges(messaging.parts)
    page = await changes.after(supplier, conversation, 5, 2)
    rest = await changes.after(supplier, conversation, page.revision, 2)

    assert set(page.deleted) == {item.id for item in sent[:3]}
    assert (page.revision, page.more) == (6, True)
    assert [item.id for item in rest.items] == [sent[4].id]
    assert rest.more is False


async def test_a_reaction_names_its_person_so_each_side_knows_its_own(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    sent = await messaging.messages.send(store, conversation, text("a"))
    await messaging.messages.react(supplier, conversation, sent.id, "🔥")

    [mine] = (await messaging.messages.history(store, conversation, MessagePage())).items
    [theirs] = (await messaging.messages.history(supplier, conversation, MessagePage())).items

    assert (mine.my_reaction, theirs.my_reaction) == (None, "🔥")
    assert mine.reacted_by == theirs.reacted_by == {str(supplier.user_id): "🔥"}
    assert mine.reactions == {"🔥": 1}


async def test_receipts_only_move_forward_and_a_repeat_tells_nobody(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    for name in ("a", "b"):
        await messaging.messages.send(store, conversation, text(name))
    messaging.topics.frames.clear()

    await messaging.receipts.delivered(supplier, conversation, 2)
    delivered = (await messaging.messages.history(store, conversation, MessagePage())).items
    await messaging.receipts.delivered(supplier, conversation, 2)
    await messaging.receipts.read(supplier, conversation, 1)
    await messaging.receipts.read(supplier, conversation, 1)
    await messaging.receipts.read(supplier, conversation, 99)
    read = (await messaging.messages.history(store, conversation, MessagePage())).items
    listed = await messaging.conversations.get(store, conversation)

    assert [(item.delivered, item.read) for item in delivered] == [(True, False)] * 2
    assert [(item.delivered, item.read) for item in read] == [(True, True)] * 2
    assert [kind for kind, _ in messaging.topics.frames] == ["delivered", "read", "read"]
    assert (listed.peer.read, listed.peer.delivered, listed.read_seq) == (2, 2, 2)


async def test_the_list_pages_with_pinned_first_whatever_their_age(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    supplier = Actor(
        messaging.accounts.add("Поставщик", AccountKind.SUPPLIER),
        uuid.uuid4(),
        AccountKind.SUPPLIER,
    )
    opened: list[uuid.UUID] = []
    for index in range(5):
        store_org = messaging.accounts.add(f"Магазин {index}", AccountKind.STORE)
        person = Actor(store_org, uuid.uuid4(), AccountKind.STORE)
        conversation = await messaging.conversation(store_org, supplier.org_id, person.user_id)
        await messaging.messages.send(person, conversation, text("hi"))
        async with messaging.db.transactions.begin(
            TenancyScope(person.user_id, store_org)
        ) as session:
            at = datetime(2026, 12, 1, tzinfo=UTC) + timedelta(hours=index)
            await session.execute(
                update(Conversation)
                .where(Conversation.id == conversation)
                .values(last_message_at=at)
            )
        opened.append(conversation)
    await messaging.conversations.update(supplier, opened[0], pinned=True, hidden=None)

    seen: list[uuid.UUID] = []
    cursor: str | None = None
    for _ in range(3):
        page = await messaging.conversations.page(supplier, ConversationQuery(None, 2, cursor))
        seen.extend(item.id for item in page.items)
        cursor = page.next_cursor

    assert seen == [opened[0], opened[4], opened[3], opened[2], opened[1]]
    assert cursor is None


async def test_a_pin_and_a_block_reach_the_other_tabs(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, supplier, conversation = await sides(messaging)
    await messaging.conversations.update(store, conversation, pinned=True, hidden=None)
    await messaging.conversations.block(store, conversation, blocked=True)

    assert messaging.topics.frames == [
        ("changed", ((store.org_id,), conversation)),
        ("changed", ((store.org_id, supplier.org_id), conversation)),
    ]
