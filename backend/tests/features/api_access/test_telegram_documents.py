"""Sending and downloading Telegram documents through the connected bot."""

import uuid

import httpx
from redis.asyncio import Redis

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.telegram import Telegram, TelegramDraft
from gorbusha.features.api_access.application.telegram_commands import TelegramCommands
from gorbusha.features.api_access.application.telegram_sender import TelegramParts
from gorbusha.features.api_access.domain.keys import TelegramMode, WebhookEvent
from gorbusha.features.api_access.infrastructure.telegram import TelegramHttp
from gorbusha.features.shop_bot.contracts.bot import BotTarget
from gorbusha.features.workspaces.contracts import PUBLIC_ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.api_access.test_telegram import TOKEN, Bot, access, box, inbox
from tests.features.catalog.test_market import row, seed_supplier
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_the_connected_bot_sends_and_downloads_documents(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis
) -> None:
    del run_slot
    supplier = await seed_supplier(db, (row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),))
    user = uuid.uuid4()
    ports = PortDirectory()
    ports.install([PUBLIC_ACCOUNT_READER.bind(AccountDirectory())])
    bot = Bot()
    service = Telegram(
        TelegramParts(
            db.transactions,
            bot,
            box(),
            TelegramCommands(ports),
            "https://gorbusha.example",
            ports,
            inbox(db, valkey),
        )
    )
    await service.connect(
        access(supplier, user),
        TelegramDraft(TOKEN, "42", [WebhookEvent.ORDER_CREATED], TelegramMode.WEBHOOK),
    )
    bot.files["file-1"] = b"workbook"

    assert await service.sender.send_document(
        BotTarget(supplier, 42), "order.xlsx", b"book", "Файл"
    )
    assert await service.sender.download_document(supplier, "file-1") == b"workbook"
    assert await service.sender.download_document(supplier, "missing") == b""
    assert (
        await service.sender.send_document(BotTarget(uuid.uuid4(), 42), "order.xlsx", b"book")
        is False
    )
    await service.sender.delete(BotTarget(supplier, 42), 77)
    assert bot.deleted_messages == [(TOKEN, "42", 77)]
    token, chat_id, filename, content, caption = bot.documents[-1]
    assert (token, chat_id, filename, content, caption) == (
        TOKEN,
        "42",
        "order.xlsx",
        b"book",
        "Файл",
    )


async def test_http_transport_uploads_and_downloads_a_document() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/sendDocument"):
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})
        if request.url.path.endswith("/getFile"):
            return httpx.Response(200, json={"ok": True, "result": {"file_path": "docs/a.xlsx"}})
        if request.url.path.endswith("/file/bot123:abc/docs/a.xlsx"):
            return httpx.Response(200, content=b"workbook")
        return httpx.Response(404)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="https://api.telegram.org"
    ) as client:
        http = TelegramHttp(client)
        await http.send_document("123:abc", "42", "order.xlsx", b"book", "Файл")
        downloaded = await http.download_file("123:abc", "file-1")

    assert downloaded == b"workbook"
    assert len(requests) == 3
    sent = requests[0]
    assert sent.headers["content-type"].startswith("multipart/form-data")
    assert b'filename="order.xlsx"' in sent.content
    assert b"book" in sent.content
    assert requests[1].url.path.endswith("/getFile")
