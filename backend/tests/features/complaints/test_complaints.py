"""The complaint flow: file, review, decide and sanction (moderation plan)."""

from collections.abc import Collection, Mapping
from datetime import UTC, datetime
from typing import cast
from uuid import UUID

import pytest

from gorbusha.core.email.messages import OutgoingEmail
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import Disposition, ObjectStorage, PresignedRequest
from gorbusha.features.complaints.application.admin import AdminComplaints
from gorbusha.features.complaints.application.complaints import Complaints
from gorbusha.features.complaints.application.facts import (
    AdminQuery,
    ComplaintDraft,
    HistoryEntry,
    IncomingFile,
    Sanction,
    StatusChange,
)
from gorbusha.features.complaints.application.notify import ComplaintNotifier
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER, AccountProfile
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_MODERATION,
    ACCOUNT_READER,
    PUBLIC_ACCOUNT_READER,
)
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


class MemoryObjects:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    async def put(self, key: str, body: bytes, *, content_type: str) -> None:
        self.objects[key] = (body, content_type)

    async def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    async def presign_get(
        self, key: str, *, filename: str, disposition: Disposition, content_type: str | None = None
    ) -> PresignedRequest:
        del filename, disposition, content_type
        return PresignedRequest("GET", f"https://s3.example/{key}", {}, datetime.now(UTC))


class MailSink:
    def __init__(self) -> None:
        self.sent: list[OutgoingEmail] = []

    async def enqueue(self, session: object, email: OutgoingEmail) -> None:
        del session
        self.sent.append(email)


class Profiles:
    async def profile(self, session: object, user_id: UUID) -> AccountProfile:
        del session, user_id
        return AccountProfile("Анна", "ru", None, "RU", "anna@example.ru")

    async def names(
        self, session: object, user_ids: Collection[UUID]
    ) -> Mapping[UUID, str]:
        del session
        return {user_id: "Анна" for user_id in user_ids}


class Moderation:
    def __init__(self) -> None:
        self.calls: list[tuple[str, UUID, str]] = []

    async def restrict(self, account_id: UUID, reason: str) -> None:
        self.calls.append(("restrict", account_id, reason))

    async def reinstate(self, account_id: UUID, reason: str) -> None:
        self.calls.append(("reinstate", account_id, reason))

    async def block(self, account_id: UUID, reason: str) -> None:
        self.calls.append(("block", account_id, reason))

    async def unblock(self, account_id: UUID, reason: str) -> None:
        self.calls.append(("unblock", account_id, reason))


def services(
    homes: DatabaseAccess,
) -> tuple[Complaints, AdminComplaints, MemoryObjects, MailSink, Moderation]:
    objects, mail, moderation = MemoryObjects(), MailSink(), Moderation()
    ports = PortDirectory()
    directory = AccountDirectory()
    ports.install(
        [
            ACCOUNT_READER.bind(directory),
            PUBLIC_ACCOUNT_READER.bind(directory),
            ACCOUNT_PROFILE_READER.bind(Profiles()),
            ACCOUNT_MODERATION.bind(moderation),
        ]
    )
    notifier = ComplaintNotifier(mail, ports)  # type: ignore[arg-type]
    storage = cast("dict[Home, ObjectStorage]", {Home.RU: objects, Home.EU: objects})
    return (
        Complaints(homes.transactions, ports, storage, notifier),
        AdminComplaints(homes.transactions, ports, storage, notifier),
        objects,
        mail,
        moderation,
    )


async def test_the_whole_complaint_flow(homes: DatabaseAccess) -> None:
    store, user, suppliers = await seed(homes)
    supplier, _ = suppliers[0]
    complaints, admin, objects, mail, moderation = services(homes)
    detail = await complaints.create(
        Home.RU,
        store,
        user,
        ComplaintDraft(
            "supplier",
            supplier,
            "fraud",
            "Не отправил оплаченный заказ и перестал отвечать.",
            (IncomingFile("screen.png", "image/png", b"png"),),
        ),
    )
    complaint = detail.complaint
    assert complaint.reference.startswith("C-RU-")
    assert complaint.status == "new"
    assert complaint.target_name
    assert complaint.attachments[0].url is not None
    assert len(objects.objects) == 1
    assert len(mail.sent) == 1

    with pytest.raises(AppError, match="complaint_already_open"):
        await complaints.create(
            Home.RU,
            store,
            user,
            ComplaintDraft("supplier", supplier, "fraud", "Повторная жалоба."),
        )
    with pytest.raises(AppError, match="attachments_total_too_large"):
        await complaints.create(
            Home.RU,
            store,
            user,
            ComplaintDraft(
                "supplier",
                supplier,
                "rules",
                "Слишком много доказательств.",
                tuple(
                    IncomingFile(f"part-{index}.png", "image/png", b"x" * (9 * 1024 * 1024))
                    for index in range(3)
                ),
            ),
        )
    with pytest.raises(AppError, match="complaint_own_account"):
        await complaints.create(
            Home.RU, store, user, ComplaintDraft("store", store, "other", "На себя.")
        )

    page = await admin.list(AdminQuery())
    assert page.counts["new"] == 1
    assert page.items[0].reference == complaint.reference
    found = await admin.detail(complaint.id)
    assert found.target_owner_id is not None
    assert found.target_status == "active"
    assert found.events == ()

    reviewed = await admin.change_status(
        complaint.id, StatusChange("reviewing", "Проверяем переписку.")
    )
    assert reviewed.complaint.status == "reviewing"
    assert reviewed.events[-1].kind == "status"
    assert len(mail.sent) == 2

    noted = await admin.history(
        complaint.id, HistoryEntry("comment", "Проверить оплату по счёту.")
    )
    assert noted.events[-1].internal is True
    own = await complaints.get(Home.RU, store, complaint.id)
    assert all(not event.internal for event in own.events)
    assert "Проверить оплату" not in [event.body for event in own.events]

    asked = await admin.history(
        complaint.id, HistoryEntry("request_info", "Пришлите номер платежа.")
    )
    assert asked.complaint.status == "reviewing"
    assert any(event.kind == "request_info" for event in asked.events)
    assert len(mail.sent) == 3

    warned = await admin.history(
        complaint.id, HistoryEntry("warning", "Нарушение правил платформы.")
    )
    assert any(event.kind == "warning" for event in warned.events)
    assert len(mail.sent) == 4

    restricted = await admin.sanction(complaint.id, Sanction("restrict", "Проверка"))
    assert restricted.events[-1].kind == "restrict"
    assert moderation.calls[-1][0] == "restrict"
    blocked = await admin.sanction(complaint.id, Sanction("block", "Повторное нарушение"))
    assert blocked.events[-1].kind == "block"
    assert moderation.calls[-1][0] == "block"

    decided = await admin.change_status(
        complaint.id, StatusChange("confirmed", "Нарушение подтверждено.")
    )
    assert decided.complaint.resolution == "Нарушение подтверждено."
    assert decided.complaint.status == "confirmed"

    listed = await complaints.list(Home.RU, store)
    assert [item.reference for item in listed] == [complaint.reference]

    closed = await admin.change_status(complaint.id, StatusChange("closed"))
    assert closed.complaint.status == "closed"
