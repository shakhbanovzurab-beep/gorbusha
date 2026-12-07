"""A message's files: held, linked, previewed and given back (G4.3)."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.messages import (
    FromFile,
    FromUpload,
    IncomingMessage,
    MessagePage,
)
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.messaging.bench import Messaging
from tests.harness.connections import fetch_value
from tests.harness.run_slot import RunSlot


def store(org: uuid.UUID, user: uuid.UUID) -> Actor:
    return Actor(Home.RU, org, user, AccountKind.STORE)


async def seeded(
    messaging: Messaging,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    store_org = messaging.accounts.add("Техномир", AccountKind.STORE)
    supplier_org = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER)
    user = uuid.uuid4()
    messaging.profiles.names_by_id[user] = "Анна"
    conversation = await messaging.conversation(store_org, supplier_org, user)
    return store_org, user, conversation


async def test_an_image_is_held_linked_and_previewed(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org, user, conversation = await seeded(messaging)
    upload = uuid.uuid4()
    held = messaging.held.add(upload, "Новая партия.png", "image/png", 120)
    actor = store(store_org, user)

    sent = await messaging.messages.send(
        actor,
        conversation,
        IncomingMessage(
            "c-1",
            MessageKind.IMAGE,
            {"caption": "Новая партия"},
            attachments=(FromUpload(upload),),
        ),
    )
    page = await messaging.messages.history(actor, conversation, MessagePage())
    link = await messaging.messages.download(actor, conversation, sent.id, sent.attachments[0].id)

    assert sent.attachments[0].held_id == held.id
    assert sent.attachments[0].url == f"https://files.test/{held.id}"
    assert sent.attachments[0].image is True
    assert sent.attachments[0].name == "Новая партия.png"
    assert page.items[0].attachments[0].url == sent.attachments[0].url
    assert link.url == sent.attachments[0].url
    assert messaging.held.prepared == [held.id]


async def test_a_retried_send_keeps_one_message_and_one_attachment(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org, user, conversation = await seeded(messaging)
    upload = uuid.uuid4()
    messaging.held.add(upload, "Договор.pdf", "application/pdf", 40)
    actor = store(store_org, user)
    incoming = IncomingMessage(
        "c-1",
        MessageKind.DOCUMENT,
        {},
        attachments=(FromUpload(upload),),
    )

    first = await messaging.messages.send(actor, conversation, incoming)
    second = await messaging.messages.send(actor, conversation, incoming)
    page = await messaging.messages.history(actor, conversation, MessagePage())

    assert first.id == second.id
    assert len(page.items) == 1
    assert len(page.items[0].attachments) == 1


async def test_a_file_manager_file_is_held_as_a_copy(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org, user, conversation = await seeded(messaging)
    file_id = uuid.uuid4()
    messaging.held.add(file_id, "Склад.png", "image/png", 50)

    sent = await messaging.messages.send(
        store(store_org, user),
        conversation,
        IncomingMessage(
            "c-1",
            MessageKind.IMAGE,
            {},
            attachments=(FromFile(file_id),),
        ),
    )

    assert sent.attachments[0].held_id == file_id
    assert sent.attachments[0].url == f"https://files.test/{file_id}"


async def test_deleting_the_message_gives_its_file_back(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    store_org, user, conversation = await seeded(messaging)
    upload = uuid.uuid4()
    held = messaging.held.add(upload, "Договор.pdf", "application/pdf", 40)
    actor = store(store_org, user)
    sent = await messaging.messages.send(
        actor,
        conversation,
        IncomingMessage(
            "c-1",
            MessageKind.DOCUMENT,
            {},
            attachments=(FromUpload(upload),),
        ),
    )

    await messaging.messages.delete(actor, conversation, [sent.id], single=True)
    left = await fetch_value(
        run_slot.claimed.connections[Home.RU],
        "SELECT count(*) FROM message_attachment_releases WHERE held_object_id = %s",
        (held.id,),
    )
    # The route gives the file back right after its commit; the tick is the same drain.
    await messaging.releases.owner(TenancyScope(Home.RU, user))

    assert held.id in messaging.held.released
    assert left == 0


async def test_a_text_with_a_file_and_a_foreign_download_are_refused(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store_org, user, conversation = await seeded(messaging)
    upload = uuid.uuid4()
    messaging.held.add(upload)
    actor = store(store_org, user)

    with pytest.raises(AppError) as text:
        await messaging.messages.send(
            actor,
            conversation,
            IncomingMessage(
                "c-1",
                MessageKind.TEXT,
                {"text": "Привет"},
                attachments=(FromUpload(upload),),
            ),
        )
    sent = await messaging.messages.send(
        actor,
        conversation,
        IncomingMessage(
            "c-2",
            MessageKind.DOCUMENT,
            {},
            attachments=(FromUpload(upload),),
        ),
    )
    with pytest.raises(AppError) as foreign:
        await messaging.messages.download(
            store(uuid.uuid4(), user), conversation, sent.id, sent.attachments[0].id
        )

    assert text.value.code == "message_body_invalid"
    assert foreign.value.code == "conversation_not_found"
