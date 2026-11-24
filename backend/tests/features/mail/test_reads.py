"""Reading and flagging stored messages (G8.12)."""

import uuid
from datetime import UTC, datetime

from pydantic import SecretStr

from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.mail.application.mail import FlagChange, Mail, MailParts
from gorbusha.features.mail.infrastructure.message_records import Folder, Message
from gorbusha.features.mail.infrastructure.records import Mailbox
from gorbusha.features.mail.settings import TimewebMailSettings
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


async def test_a_folder_lists_its_messages_and_reading_marks_one_seen(
    homes: DatabaseAccess,
) -> None:
    store, user, _ = await seed(homes)
    folder_id, message_id = uuid.uuid4(), uuid.uuid4()
    now = datetime.now(UTC)
    async with homes.transactions.begin(TenancyScope(Home.RU, org_id=store)) as session:
        session.add(
            Mailbox(
                id=uuid.uuid4(),
                org_id=store,
                created_by=user,
                address="shop@x-trajectory.ru",
                local_part="shop",
                password_ciphertext=b"x",
                status="ready",
                imap_host="imap.timeweb.ru",
                imap_port=993,
                smtp_host="smtp.timeweb.ru",
                smtp_port=465,
            )
        )
        session.add(
            Folder(
                id=folder_id,
                org_id=store,
                name="INBOX",
                role="inbox",
                unread=1,
                total=1,
                last_uid=1,
            )
        )
        session.add(
            Message(
                id=message_id,
                org_id=store,
                folder_id=folder_id,
                uid=1,
                message_id="<m1@example.com>",
                thread_key="m1@example.com",
                subject="Заказ 42",
                from_name="Анна",
                from_address="anna@example.com",
                to_addresses=[{"name": "", "address": "shop@x-trajectory.ru"}],
                cc_addresses=[],
                sent_at=now,
                received_at=now,
                size_bytes=10,
                seen=False,
                starred=False,
                deleted=False,
                draft=False,
                has_attachments=False,
                snippet="Привет",
                body_text="Привет",
                body_html=None,
            )
        )
    mail = Mail(
        homes.transactions,
        MailParts(
            TimewebMailSettings(
                timeweb_token=SecretStr("t"), timeweb_mail_domain="x-trajectory.ru"
            ),
            None,
            {},
            PortDirectory(),
            lambda: now,
        ),
    )

    folders = await mail.folders(Home.RU, store)
    rows = await mail.messages(Home.RU, store, folder_id=folder_id, query=None, limit=10)
    detail = await mail.message(Home.RU, store, message_id)
    changed = await mail.set_flags(Home.RU, store, message_id, FlagChange(seen=True, starred=True))

    assert [(item.role, item.unread) for item in folders] == [("inbox", 1)]
    assert [(item.subject, item.from_address) for item in rows] == [
        ("Заказ 42", "anna@example.com")
    ]
    assert detail.body_text == "Привет"
    assert (changed.seen, changed.starred) == (True, True)

    insight = await mail.insight(Home.RU, store, message_id)
    assert insight.waiting is False
    assert insight.summary == "Привет"

    archive_id = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, org_id=store)) as session:
        session.add(Folder(id=archive_id, org_id=store, name="Archive", role="archive"))
    moved = await mail.move(Home.RU, store, message_id, archive_id)
    assert moved.folder_id == archive_id
