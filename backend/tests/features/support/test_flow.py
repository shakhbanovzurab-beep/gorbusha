"""The support flow: open, reply, notes, resolve, rate and reopen (G7.2-G7.3)."""

import uuid
from collections.abc import Collection, Mapping
from datetime import UTC, datetime
from typing import cast

import pytest

from gorbusha.core.email.messages import OutgoingEmail
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import Disposition, ObjectStorage, PresignedRequest
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER, AccountProfile
from gorbusha.features.support.application.facts import (
    IncomingFile,
    ReplyDraft,
    TicketDraft,
    TicketUpdate,
)
from gorbusha.features.support.application.notify import SupportNotifier
from gorbusha.features.support.application.operator import (
    OperatorMessage,
    OperatorQuery,
    OperatorTickets,
)
from gorbusha.features.support.application.tickets import Tickets
from gorbusha.features.support.contracts import SUPPORT_EVENTS
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


class MemoryObjects:
    """An object store that keeps bytes in memory and signs a fake URL."""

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
        return PresignedRequest(
            method="GET",
            url=f"https://s3.example/{key}",
            headers={},
            expires_at=datetime.now(UTC),
        )


class MailSink:
    """The mail rows a reply would write."""

    def __init__(self) -> None:
        self.sent: list[OutgoingEmail] = []

    async def enqueue(self, session: object, email: OutgoingEmail) -> None:
        del session
        self.sent.append(email)


class Profiles:
    """One profile with an address."""

    async def profile(self, session: object, user_id: uuid.UUID) -> AccountProfile:
        del session, user_id
        return AccountProfile("Анна", "ru", None, "RU", "anna@example.ru")

    async def names(
        self, session: object, user_ids: Collection[uuid.UUID]
    ) -> Mapping[uuid.UUID, str]:
        del session
        return {user_id: "Анна" for user_id in user_ids}


def ports() -> PortDirectory:
    directory = PortDirectory()
    directory.install(
        [ACCOUNT_READER.bind(AccountDirectory()), ACCOUNT_PROFILE_READER.bind(Profiles())]
    )
    return directory


def services(homes: DatabaseAccess) -> tuple[Tickets, OperatorTickets, MemoryObjects, MailSink]:
    objects = MemoryObjects()
    mail = MailSink()
    notifier = SupportNotifier(mail, ports())  # type: ignore[arg-type]
    outbox = EventOutbox(EventTypes(SUPPORT_EVENTS))
    storage = cast("dict[Home, ObjectStorage]", {Home.RU: objects, Home.EU: objects})
    return (
        Tickets(homes.transactions, ports(), storage, notifier, outbox),
        OperatorTickets(homes.transactions, storage, notifier, outbox),
        objects,
        mail,
    )


async def test_the_whole_support_flow(homes: DatabaseAccess) -> None:
    store, user, _ = await seed(homes)
    tickets, operator, objects, mail = services(homes)
    detail = await tickets.create(
        Home.RU,
        store,
        user,
        TicketDraft(
            subject="Не приходит заказ",
            category="bug",
            body="Заказ отправлен неделю назад.",
            files=(IncomingFile("screen.png", "image/png", b"png"),),
        ),
    )
    assert detail.ticket.number == 1
    assert detail.ticket.status == "open"
    assert [message.author for message in detail.messages] == ["you", "system"]
    assert detail.messages[0].attachments[0].url is not None
    assert len(objects.objects) == 1
    assert len(mail.sent) == 1

    reply = await operator.reply(
        Home.RU, detail.ticket.id, OperatorMessage(body="Проверяем у поставщика.")
    )
    assert reply.conversation.status == "pending"
    assert reply.conversation.unread_count == 0
    assert len(mail.sent) == 2
    note = await operator.reply(
        Home.RU, detail.ticket.id, OperatorMessage(body="Внутренняя заметка", internal=True)
    )
    assert note.messages[-1].kind == "note"

    opened = await tickets.get(Home.RU, store, detail.ticket.id)
    assert opened.ticket.unread is False
    assert [message.author for message in opened.messages] == ["you", "system", "support"]
    assert "Внутренняя заметка" not in [message.body for message in opened.messages]

    resolved = await tickets.update(
        Home.RU, store, detail.ticket.id, TicketUpdate(status="resolved")
    )
    assert resolved.ticket.status == "resolved"
    rated = await tickets.update(Home.RU, store, detail.ticket.id, TicketUpdate(rating="good"))
    assert rated.ticket.rating == "good"
    with pytest.raises(AppError, match="ticket_rating_taken"):
        await tickets.update(Home.RU, store, detail.ticket.id, TicketUpdate(rating="bad"))

    reopened = await tickets.reply(
        Home.RU, store, user, detail.ticket.id, ReplyDraft(body="Проблема повторилась.")
    )
    assert reopened.ticket.status == "open"
    assert reopened.messages[-1].body == "Проблема повторилась."

    page = await operator.list(OperatorQuery())
    assert page.items[0].user_email == "anna@example.ru"
    assert page.counts["all"] == 1
    assert await operator.canned()


async def test_an_operator_note_is_not_in_the_person_s_thread(homes: DatabaseAccess) -> None:
    store, user, _ = await seed(homes)
    tickets, operator, _, _ = services(homes)
    detail = await tickets.create(Home.RU, store, user, TicketDraft("Тема", "other", "Текст"))
    await operator.reply(
        Home.RU, detail.ticket.id, OperatorMessage(body="Только для команды", internal=True)
    )
    opened = await tickets.get(Home.RU, store, detail.ticket.id)
    assert "Только для команды" not in [message.body for message in opened.messages]
    admin = await operator.detail(detail.ticket.id)
    assert "Только для команды" in [message.body for message in admin.messages]
