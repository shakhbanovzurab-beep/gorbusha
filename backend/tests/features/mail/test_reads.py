"""Views, search, conversations, labels and «Waiting for you» over the mirror (ADR 0100)."""

import uuid
from datetime import UTC, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import select

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.mail.application.changes import MailChanges
from gorbusha.features.mail.application.facts import MailView, SearchFilter
from gorbusha.features.mail.application.leo_waiting import LeoWaiting
from gorbusha.features.mail.application.organizing import MailOrganizing
from gorbusha.features.mail.application.reads import MailReads
from gorbusha.features.mail.application.sync import MailSync
from gorbusha.features.mail.application.sync_store import SyncStore
from gorbusha.features.mail.infrastructure.message_records import Message
from gorbusha.features.mail.infrastructure.reading_records import Reading, SenderFeedback
from tests.features.mail.world import ADDRESS, MemoryGate, account, email, locks_of, server
from tests.harness.database_access import DatabaseAccess
from tests.support.unused_objects import UNUSED_OBJECTS


async def nothing(org_id: uuid.UUID, ids: object) -> None:
    del org_id, ids


async def mirrored(db: DatabaseAccess, valkey: Redis) -> tuple[uuid.UUID, MemoryGate]:
    """An account whose mirror holds a conversation, a newsletter and a sent reply."""
    org_id, _ = await account(db)
    mailbox = server()
    inbox = mailbox.folders["INBOX"]
    inbox.add(
        email(
            "Поставка iPhone 17",
            "Сможете ли подтвердить цену до пятницы?",
            Message_ID="<a@x>",
            ago=30,
        )
    )
    inbox.add(
        email(
            "Re: Поставка iPhone 17",
            "Ждём ответа 🙏",
            Message_ID="<b@x>",
            In_Reply_To="<a@x>",
            References="<a@x>",
            ago=10,
        ),
        {"\\Flagged"},
    )
    inbox.add(
        email(
            "Скидки недели",
            "Распродажа",
            sender="news@shop.example",
            List_Unsubscribe="<mailto:u@x>",
        )
    )
    mailbox.folders["Sent"].add(
        email(
            "Re: Поставка iPhone 17",
            "Подтвердим завтра",
            sender=ADDRESS,
            to="anna@example.com",
            In_Reply_To="<a@x>",
            References="<a@x>",
            ago=20,
        ),
        {"\\Seen"},
    )
    locks = locks_of(valkey)
    gate = MemoryGate(db, mailbox, locks)
    await MailSync(gate, SyncStore(db.transactions, UNUSED_OBJECTS), locks, nothing, nothing).sync(
        org_id
    )
    return org_id, gate


async def test_views_search_and_conversations(db: DatabaseAccess, valkey: Redis) -> None:
    org_id, _ = await mirrored(db, valkey)
    reads = MailReads(db.transactions, UNUSED_OBJECTS)

    inbox = await reads.page(org_id, SearchFilter(view=MailView.INBOX, threads=True), None, 10)
    important = await reads.page(org_id, SearchFilter(view=MailView.IMPORTANT), None, 10)
    found = await reads.page(org_id, SearchFilter(view=MailView.ALL, query="цену"), None, 10)
    by_sender = await reads.page(org_id, SearchFilter(view=MailView.ALL, sender="news@"), None, 10)
    paged = await reads.page(org_id, SearchFilter(view=MailView.INBOX), None, 2)
    rest = await reads.page(org_id, SearchFilter(view=MailView.INBOX), paged.next_cursor, 2)

    assert [(m.subject, m.thread_size) for m in inbox.items] == [
        ("Скидки недели", 1),
        ("Re: Поставка iPhone 17", 3),
    ]
    assert [m.subject for m in important.items] == ["Re: Поставка iPhone 17"]
    assert [m.subject for m in found.items] == ["Поставка iPhone 17"]
    assert [m.from_address for m in by_sender.items] == ["news@shop.example"]
    assert len(paged.items) == 2
    assert len(rest.items) == 1
    assert rest.next_cursor is None
    thread = await reads.thread(org_id, inbox.items[1].id)
    assert [item.folder_role for item in thread] == ["inbox", "sent", "inbox"]
    assert "🙏" in thread[-1].body_text


async def test_labels_put_on_messages_and_counted(db: DatabaseAccess, valkey: Redis) -> None:
    org_id, gate = await mirrored(db, valkey)
    organizing = MailOrganizing(db.transactions, gate)
    reads = MailReads(db.transactions, UNUSED_OBJECTS)
    label = await organizing.create_label(org_id, "Поставщики 📦", "violet")
    page = await reads.page(org_id, SearchFilter(view=MailView.INBOX), None, 10)

    await MailChanges(db.transactions, gate).label(org_id, [page.items[0].id], label.id, on=True)
    labelled = await reads.page(
        org_id, SearchFilter(view=MailView.LABEL, label_id=label.id), None, 10
    )
    labels = await reads.labels(org_id)

    assert [m.id for m in labelled.items] == [page.items[0].id]
    assert [(item.name, item.total) for item in labels] == [("Поставщики 📦", 1)]


async def test_waiting_for_you_takes_corrections_and_teaches_the_sender(
    db: DatabaseAccess, valkey: Redis
) -> None:
    org_id, _ = await mirrored(db, valkey)
    async with db.transactions.begin(TenancyScope(org_id=org_id)) as session:
        rows = list(await session.scalars(select(Message).where(Message.folder_id.is_not(None))))
        by_subject = {row.subject: row for row in rows if row.from_address != ADDRESS}
        question = by_subject["Поставка iPhone 17"]
        follow_up = by_subject["Re: Поставка iPhone 17"]
        news = by_subject["Скидки недели"]
        for row, triage in ((question, "needs_you"), (follow_up, "needs_you"), (news, "low")):
            reading = await session.get(Reading, row.id)
            assert reading is not None
            reading.status, reading.source, reading.triage = "ready", "model", triage
            reading.urgency = "high"
            reading.reply_by = datetime.now(UTC) + timedelta(days=1)
    waiting = LeoWaiting(db.transactions)

    listed = await waiting.waiting(org_id)
    await waiting.act(org_id, follow_up.id, "dismiss", None)
    after = await waiting.waiting(org_id)
    async with db.transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
        feedback = await session.get(SenderFeedback, (org_id, "anna@example.com"))

    # Первое письмо цепочки уже отвечено из «Отправленных»: оно не ждёт человека.
    assert [item.message.subject for item in listed] == ["Re: Поставка iPhone 17"]
    assert after == ()
    assert feedback is not None
    assert feedback.dismissed == 1
    await waiting.act(org_id, follow_up.id, "confirm", None)
    await waiting.act(org_id, follow_up.id, "snooze", datetime.now(UTC) + timedelta(hours=3))
    assert await waiting.waiting(org_id) == ()
    await waiting.act(org_id, follow_up.id, "undo", None)
    assert [item.message.subject for item in await waiting.waiting(org_id)] == [
        "Re: Поставка iPhone 17"
    ]
