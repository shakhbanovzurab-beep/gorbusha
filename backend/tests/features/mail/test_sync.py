"""A sync pass mirrors the server without side effects and without duplicates (ADR 0100)."""

import uuid

from redis.asyncio import Redis
from sqlalchemy import select

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.mail.application.changes import MailChanges
from gorbusha.features.mail.application.facts import FlagChange
from gorbusha.features.mail.application.sync import MailSync
from gorbusha.features.mail.application.sync_store import SyncStore
from gorbusha.features.mail.infrastructure.message_records import Folder, Message
from gorbusha.features.mail.infrastructure.reading_records import Reading
from tests.features.mail.world import MemoryGate, Server, account, email, locks_of, server
from tests.harness.database_access import DatabaseAccess
from tests.support.unused_objects import UNUSED_OBJECTS


class Recorder:
    """What the pass asked Leo to read and announced to the cabinet."""

    def __init__(self) -> None:
        self.read: list[uuid.UUID] = []
        self.frames: list[dict[str, object]] = []

    async def readings(self, org_id: uuid.UUID, ids: list[uuid.UUID]) -> None:
        del org_id
        self.read.extend(ids)

    async def announce(self, org_id: uuid.UUID, frame: dict[str, object]) -> None:
        del org_id
        self.frames.append(frame)


def sync_of(db: DatabaseAccess, mailbox: Server, valkey: Redis, recorder: Recorder) -> MailSync:
    locks = locks_of(valkey)
    return MailSync(
        MemoryGate(db, mailbox, locks),
        SyncStore(db.transactions, UNUSED_OBJECTS),
        locks,
        recorder.readings,
        recorder.announce,
    )


async def messages(db: DatabaseAccess, org_id: uuid.UUID) -> list[tuple[str, str, bool, bool]]:
    async with db.transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
        rows = await session.execute(
            select(Folder.name, Message.subject, Message.seen, Message.starred)
            .join(Folder, Folder.id == Message.folder_id)
            .order_by(Message.subject)
        )
        return [(row[0], row[1], row[2], row[3]) for row in rows]


async def test_a_pass_mirrors_new_mail_unread_once_and_queues_leo(
    db: DatabaseAccess, valkey: Redis
) -> None:
    org_id, _ = await account(db)
    mailbox = server()
    mailbox.folders["INBOX"].add(email("Заказ 42 😀", "Подтвердите, пожалуйста, до пятницы"))
    mailbox.folders["INBOX"].add(email("Счёт", "Во вложении счёт"), {"\\Seen"})
    recorder = Recorder()
    sync = sync_of(db, mailbox, valkey, recorder)

    first = await sync.sync(org_id)
    second = await sync.sync(org_id)

    assert (first.messages, second.messages) == (2, 0)
    assert await messages(db, org_id) == [
        ("INBOX", "Заказ 42 😀", False, False),
        ("INBOX", "Счёт", True, False),
    ]
    assert all("\\Seen" not in flags for flags, _ in [mailbox.folders["INBOX"].messages[1]])
    assert len(recorder.read) == 2
    assert recorder.frames == [{"type": "mail.changed", "added": 2, "changed": 0}]
    async with db.transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
        statuses = list(await session.scalars(select(Reading.status)))
    assert statuses == ["pending", "pending"]


async def test_changes_made_elsewhere_reach_the_mirror(db: DatabaseAccess, valkey: Redis) -> None:
    org_id, _ = await account(db)
    mailbox = server()
    inbox = mailbox.folders["INBOX"]
    kept = inbox.add(email("Остаётся", "текст"))
    gone = inbox.add(email("Удалят", "текст"))
    sync = sync_of(db, mailbox, valkey, Recorder())
    await sync.sync(org_id)

    inbox.messages[kept][0].update({"\\Seen", "\\Flagged"})
    del inbox.messages[gone]
    result = await sync.sync(org_id)

    assert result.changed == 2
    assert await messages(db, org_id) == [("INBOX", "Остаётся", True, True)]


async def test_a_new_uidvalidity_reloads_the_folder(db: DatabaseAccess, valkey: Redis) -> None:
    org_id, _ = await account(db)
    mailbox = server()
    inbox = mailbox.folders["INBOX"]
    inbox.add(email("Первое", "текст"))
    sync = sync_of(db, mailbox, valkey, Recorder())
    await sync.sync(org_id)

    inbox.uid_validity, inbox.messages, inbox.next_uid = 2, {}, 1
    inbox.add(email("Новое после пересборки", "текст"))
    await sync.sync(org_id)

    assert await messages(db, org_id) == [("INBOX", "Новое после пересборки", False, False)]


async def test_moving_keeps_the_folders_cursors_and_never_duplicates(
    db: DatabaseAccess, valkey: Redis
) -> None:
    org_id, _ = await account(db)
    mailbox = server()
    archive = mailbox.folders["Archive"]
    for index in range(3):
        archive.add(email(f"Архив {index}", "текст", ago=60))
    for index in range(5):
        mailbox.folders["INBOX"].add(email(f"Входящее {index}", "текст"))
    locks = locks_of(valkey)
    gate = MemoryGate(db, mailbox, locks)
    sync = sync_of(db, mailbox, valkey, Recorder())
    await sync.sync(org_id)
    async with db.transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
        archive_id = await session.scalar(select(Folder.id).where(Folder.role == "archive"))
        last = await session.scalar(select(Message.id).where(Message.subject == "Входящее 4"))
    assert archive_id is not None
    assert last is not None
    changes = MailChanges(db.transactions, gate)

    await changes.move(org_id, [last], archive_id)
    archive.add(email("Пришло в архив позже", "текст"))
    await sync.sync(org_id)
    await changes.flag(org_id, [last], FlagChange(starred=True))

    names = [(folder, subject) for folder, subject, _, _ in await messages(db, org_id)]
    assert ("Archive", "Входящее 4") in names
    assert ("Archive", "Пришло в архив позже") in names
    assert len(names) == len(set(names)) == 9
    assert any("\\Flagged" in flags for flags, _ in archive.messages.values())
