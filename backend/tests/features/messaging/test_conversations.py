"""Opening, listing, pinning, hiding and blocking conversations (G4.2)."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.messaging.application.conversation_models import Actor, ConversationQuery
from gorbusha.features.messaging.application.messages import IncomingMessage
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.messaging.bench import Messaging
from tests.harness.run_slot import RunSlot


def store(org: uuid.UUID, user: uuid.UUID) -> Actor:
    return Actor(org, user, AccountKind.STORE)


def supplier(org: uuid.UUID, user: uuid.UUID) -> Actor:
    return Actor(org, user, AccountKind.SUPPLIER)


async def test_opening_the_same_conversation_twice_returns_one_row(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org = messaging.accounts.add("Техномир", AccountKind.STORE, "+7 495 1")
    supplier_org = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER, "+7 812 2")
    user = uuid.uuid4()

    first = await messaging.conversations.create(store(store_org, user), supplier_org)
    second = await messaging.conversations.create(supplier(supplier_org, user), store_org)

    assert first.id == second.id
    assert (first.counterpart.account_id, first.counterpart.name) == (supplier_org, "Поставщик")
    assert (second.counterpart.account_id, second.counterpart.name) == (store_org, "Техномир")


async def test_the_list_shows_the_live_account_name_and_avatar(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org = messaging.accounts.add("Техномир", AccountKind.STORE, "+7 495 1")
    supplier_org = messaging.accounts.add("Старое имя", AccountKind.SUPPLIER, "+7 812 2")
    store_user, supplier_owner = uuid.uuid4(), uuid.uuid4()
    messaging.accounts.join(store_user, store_org)
    messaging.accounts.join(supplier_owner, supplier_org)
    conversation = await messaging.conversation(store_org, supplier_org, store_user)
    messaging.accounts.rename(supplier_org, "Новое имя")
    messaging.accounts.avatars[supplier_org] = "https://files.test/supplier.png"

    found = await messaging.conversations.get(store(store_org, store_user), conversation)

    assert found.counterpart.name == "Новое имя"
    assert found.counterpart.avatar_url == "https://files.test/supplier.png"


async def test_two_suppliers_do_not_open_a_direct_conversation(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    mine = messaging.accounts.add("Я", AccountKind.SUPPLIER)
    other = messaging.accounts.add("Другой", AccountKind.SUPPLIER)

    with pytest.raises(AppError) as raised:
        await messaging.conversations.create(supplier(mine, uuid.uuid4()), other)

    assert raised.value.code == "conversation_kind_invalid"


async def test_the_list_counts_unread_searches_pins_and_hides(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    store_org, supplier_org, store_user, conversation = await seeded(messaging)
    supplier_user = uuid.uuid4()
    actor = store(store_org, store_user)
    await messaging.messages.send(
        supplier(supplier_org, supplier_user),
        conversation,
        IncomingMessage("s-1", MessageKind.TEXT, {"text": "Есть в наличии?"}),
    )
    fresh = await messaging.conversations.list(actor, ConversationQuery())
    found = await messaging.conversations.list(actor, ConversationQuery(query="постав"))
    by_message = await messaging.conversations.list(actor, ConversationQuery(query="наличии"))
    await messaging.conversations.update(actor, conversation, pinned=True, hidden=None)
    pinned = await messaging.conversations.list(actor, ConversationQuery())
    await messaging.conversations.update(actor, conversation, pinned=None, hidden=True)
    hidden = await messaging.conversations.list(actor, ConversationQuery())

    assert fresh[0].counterpart.unread == 1
    assert fresh[0].last_message is not None
    assert fresh[0].last_message.text == "Есть в наличии?"
    assert [item.id for item in found] == [conversation]
    assert [item.id for item in by_message] == [conversation]
    assert pinned[0].pinned is True
    assert hidden == ()


async def test_reading_empties_the_counter_and_a_foreign_reader_is_refused(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    store_org, supplier_org, store_user, conversation = await seeded(messaging)
    supplier_user = uuid.uuid4()
    sent = await messaging.messages.send(
        supplier(supplier_org, supplier_user),
        conversation,
        IncomingMessage("s-1", MessageKind.TEXT, {"text": "Привет"}),
    )
    before = await messaging.conversations.get(store(store_org, store_user), conversation)
    await messaging.conversations.read(store(store_org, store_user), conversation, sent.seq)
    after = await messaging.conversations.get(store(store_org, store_user), conversation)
    foreign = store(uuid.uuid4(), store_user)

    with pytest.raises(AppError) as raised:
        await messaging.conversations.get(foreign, conversation)

    assert (before.counterpart.unread, after.counterpart.unread) == (1, 0)
    assert raised.value.code == "conversation_not_found"


async def seeded(messaging: Messaging) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    store_org = messaging.accounts.add("Техномир", AccountKind.STORE, "+7 495 1")
    supplier_org = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER, "+7 812 2")
    store_user = uuid.uuid4()
    messaging.profiles.names_by_id[store_user] = "Анна"
    conversation = await messaging.conversation(store_org, supplier_org, store_user)
    return store_org, supplier_org, store_user, conversation
