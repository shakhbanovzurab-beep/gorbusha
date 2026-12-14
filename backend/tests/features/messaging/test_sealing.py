"""Message bodies and previews are encrypted at rest and readable either way (ADR 0099)."""

import uuid
from collections.abc import AsyncIterator

import pytest_asyncio
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select, update

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.conversation_models import Actor, ConversationQuery
from gorbusha.features.messaging.application.messages import IncomingMessage, MessagePage
from gorbusha.features.messaging.application.seal_sweep import SealSweep
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.messaging.infrastructure.records import Conversation, Message
from gorbusha.features.messaging.infrastructure.sealing import BodySeal
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.messaging.bench import Messaging
from tests.harness.database_access import ProcessShape, open_database_access, slot_url
from tests.harness.run_slot import RunSlot


@pytest_asyncio.fixture
async def workers(run_slot: RunSlot) -> AsyncIterator[Transactions]:
    """The workers' database access: the tick sweeps every account's rows."""
    async with open_database_access(
        slot_url(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as access:
        await access.gate.verify_at_start()
        yield access.transactions


async def opened(messaging: Messaging) -> tuple[Actor, uuid.UUID]:
    store_org = messaging.accounts.add("Техномир", AccountKind.STORE)
    supplier_org = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER)
    store = Actor(store_org, uuid.uuid4(), AccountKind.STORE)
    conversation = await messaging.conversations.create(store, supplier_org)
    return store, conversation.id


async def stored(messaging: Messaging, actor: Actor, conversation_id: uuid.UUID) -> list[Message]:
    async with messaging.db.transactions.begin(
        TenancyScope(actor.user_id, actor.org_id), read_only=True
    ) as session:
        return list(
            await session.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.seq)
            )
        )


async def preview(messaging: Messaging, actor: Actor, conversation_id: uuid.UUID) -> Conversation:
    async with messaging.db.transactions.begin(
        TenancyScope(actor.user_id, actor.org_id), read_only=True
    ) as session:
        row = await session.get(Conversation, conversation_id)
        assert row is not None
        return row


async def test_a_sent_text_is_ciphertext_in_the_database_and_text_to_both_readers(
    messaging: Messaging, run_slot: RunSlot
) -> None:
    del run_slot
    store, conversation_id = await opened(messaging)
    secret = "Скидка 12% на Galaxy S26 до пятницы"

    await messaging.messages.send(
        store, conversation_id, IncomingMessage("c-1", MessageKind.TEXT, {"text": secret})
    )
    [row] = await stored(messaging, store, conversation_id)
    conversation = await preview(messaging, store, conversation_id)
    page = await messaging.messages.history(store, conversation_id, MessagePage())
    [listed] = await messaging.conversations.list(store, ConversationQuery())

    assert row.body == {}
    assert row.sealed_body is not None
    assert secret.encode() not in row.sealed_body
    assert conversation.last_message_text == ""
    assert conversation.last_message_sealed is not None
    assert page.items[0].body == {"text": secret}
    assert listed.last_message is not None
    assert listed.last_message.text == secret


async def test_the_sweep_seals_plain_rows_and_opens_them_for_a_rollback(
    messaging: Messaging, workers: Transactions
) -> None:
    store, conversation_id = await opened(messaging)
    await messaging.messages.send(
        store, conversation_id, IncomingMessage("c-1", MessageKind.TEXT, {"text": "Привет"})
    )
    async with messaging.db.transactions.begin(TenancyScope(store.user_id, store.org_id)) as s:
        await s.execute(
            update(Message)
            .where(Message.conversation_id == conversation_id)
            .values(body={"text": "Старое"}, sealed_body=None)
        )
        await s.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(last_message_text="Старое", last_message_sealed=None)
        )
    plain = (await messaging.messages.history(store, conversation_id, MessagePage())).items[0]
    ring = messaging.seal.ring
    assert ring is not None

    sealed_moved = await SealSweep(workers, messaging.seal, rotating=False).converge()
    [sealed] = await stored(messaging, store, conversation_id)
    opening = BodySeal(ring, enabled=False)
    opened_moved = await SealSweep(workers, opening, rotating=False).converge()
    [reopened] = await stored(messaging, store, conversation_id)
    conversation = await preview(messaging, store, conversation_id)

    assert plain.body == {"text": "Старое"}
    assert sealed_moved >= 2
    assert (sealed.body, sealed.sealed_body is not None) == ({}, True)
    assert opened_moved >= 2
    assert (reopened.body, reopened.sealed_body) == ({"text": "Старое"}, None)
    assert (conversation.last_message_text, conversation.last_message_sealed) == ("Старое", None)


async def test_a_body_no_key_opens_is_never_overwritten(
    messaging: Messaging, workers: Transactions
) -> None:
    store, conversation_id = await opened(messaging)
    await messaging.messages.send(
        store, conversation_id, IncomingMessage("c-1", MessageKind.TEXT, {"text": "Секрет"})
    )
    [before] = await stored(messaging, store, conversation_id)
    stranger = FernetKeyRing(SecretStr(Fernet.generate_key().decode()))

    await SealSweep(workers, BodySeal(stranger, enabled=False), rotating=False).converge()
    [after] = await stored(messaging, store, conversation_id)

    assert after.sealed_body == before.sealed_body
    assert after.body == {}


async def test_rotation_re_encrypts_under_the_active_key(
    messaging: Messaging, workers: Transactions
) -> None:
    store, conversation_id = await opened(messaging)
    await messaging.messages.send(
        store, conversation_id, IncomingMessage("c-1", MessageKind.TEXT, {"text": "Прайс"})
    )
    bench_ring = messaging.seal.ring
    assert bench_ring is not None
    old_key, new_key = (SecretStr(Fernet.generate_key().decode()) for _ in range(2))
    [written] = await stored(messaging, store, conversation_id)
    assert written.sealed_body is not None
    plain = bench_ring.decrypt(written.sealed_body)
    # Строка зашифрована прежним ключом; активным становится новый, прежний — в previous.
    async with messaging.db.transactions.begin(TenancyScope(store.user_id, store.org_id)) as s:
        await s.execute(
            update(Message)
            .where(Message.conversation_id == conversation_id)
            .values(sealed_body=FernetKeyRing(old_key).encrypt(plain))
        )
    ring = FernetKeyRing(new_key, (old_key,))

    rotated = await SealSweep(workers, BodySeal(ring, enabled=True), rotating=True).rotate()
    [after] = await stored(messaging, store, conversation_id)

    assert rotated >= 1
    assert after.sealed_body is not None
    assert FernetKeyRing(new_key).decrypt(after.sealed_body) == plain
