"""A chat appears for both sides with its first message, and a hidden one returns (G4.2)."""

import uuid

from gorbusha.features.messaging.application.conversation_models import Actor, ConversationQuery
from gorbusha.features.messaging.application.messages import IncomingMessage
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.messaging.bench import Messaging
from tests.harness.run_slot import RunSlot


def text(client_id: str, words: str) -> IncomingMessage:
    return IncomingMessage(client_id, MessageKind.TEXT, {"text": words})


async def listed(messaging: Messaging, actor: Actor) -> list[uuid.UUID]:
    return [item.id for item in await messaging.conversations.list(actor, ConversationQuery())]


async def test_opening_a_chat_shows_it_to_nobody_until_the_first_message(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org = messaging.accounts.add("Техномир", AccountKind.STORE)
    supplier_org = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER)
    store = Actor(store_org, uuid.uuid4(), AccountKind.STORE)
    supplier = Actor(supplier_org, uuid.uuid4(), AccountKind.SUPPLIER)

    opened = await messaging.conversations.create(store, supplier_org)
    before = (await listed(messaging, store), await listed(messaging, supplier))
    await messaging.messages.send(store, opened.id, text("first", "Здравствуйте"))
    after = (await listed(messaging, store), await listed(messaging, supplier))

    assert before == ([], [])
    assert after == ([opened.id], [opened.id])
    assert messaging.topics.accounts[-1] == (store_org, supplier_org)


async def test_a_hidden_chat_returns_with_a_newer_message_and_hides_again(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org = messaging.accounts.add("Техномир", AccountKind.STORE)
    supplier_org = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER)
    store = Actor(store_org, uuid.uuid4(), AccountKind.STORE)
    supplier = Actor(supplier_org, uuid.uuid4(), AccountKind.SUPPLIER)
    opened = await messaging.conversations.create(store, supplier_org)
    await messaging.messages.send(store, opened.id, text("one", "Есть iPhone?"))

    await messaging.conversations.update(supplier, opened.id, pinned=None, hidden=True)
    hidden = await listed(messaging, supplier)
    await messaging.messages.send(store, opened.id, text("two", "Ответьте, пожалуйста"))
    returned = await listed(messaging, supplier)
    facts = await messaging.conversations.get(supplier, opened.id)
    await messaging.conversations.update(supplier, opened.id, pinned=None, hidden=True)
    hidden_again = await listed(messaging, supplier)

    assert hidden == []
    assert returned == [opened.id]
    assert facts.hidden is False
    assert hidden_again == []
    assert await listed(messaging, store) == [opened.id]
