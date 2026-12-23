"""Connecting a bot, its command webhook and the playground (G5.6-G5.7)."""

import uuid
from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

import pytest
from cryptography.fernet import Fernet
from prometheus_client import CollectorRegistry
from pydantic import SecretStr
from redis.asyncio import Redis

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kv.locks import DistributedLocks
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.access import ApiAccess
from gorbusha.features.api_access.application.keys import ApiKeys, KeyDraft
from gorbusha.features.api_access.application.logs import ApiLogs
from gorbusha.features.api_access.application.playground import Playground
from gorbusha.features.api_access.application.telegram import Telegram, TelegramDraft
from gorbusha.features.api_access.application.telegram_commands import (
    CommandRequest,
    TelegramCommands,
    staff_commands,
)
from gorbusha.features.api_access.application.telegram_inbox import TelegramInbox
from gorbusha.features.api_access.application.telegram_sender import TelegramParts
from gorbusha.features.api_access.domain.keys import ApiScope, TelegramMode, WebhookEvent
from gorbusha.features.api_access.infrastructure.secrets import SecretBox
from gorbusha.features.catalog.application.open_catalog import OpenCatalogService
from gorbusha.features.catalog.contracts.events import CATALOG_EVENTS
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.orders.contracts.open import OPEN_ORDERS, OpenOrderPage, OpenOrders
from gorbusha.features.shop_bot.contracts.bot import BotCommand
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    Viewer,
)
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.catalog.catalog_seats import catalog_outbox
from tests.features.catalog.test_market import row, seed_supplier
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

TOKEN = "123456:abcdefghijklmnopqrstuvwxyzABCDEFGH"


class Bot:
    def __init__(self) -> None:
        self.webhook: tuple[str, str, str] | None = None
        self.messages: list[tuple[str, str]] = []
        self.deleted = False
        self.deleted_messages: list[tuple[str, str, int]] = []
        self.commands: tuple[BotCommand, ...] | None = None
        self.menu_button = False
        self.documents: list[tuple[str, str, str, bytes, str]] = []
        self.files: dict[str, bytes] = {}

    async def get_me(self, token: str) -> str:
        del token
        return "shop_bot"

    async def set_webhook(self, token: str, url: str, secret: str) -> None:
        self.webhook = (token, url, secret)

    async def delete_webhook(self, token: str) -> None:
        del token
        self.deleted = True

    async def set_commands(self, token: str, commands: Sequence[BotCommand]) -> None:
        del token
        self.commands = tuple(commands)

    async def set_menu_button(self, token: str) -> None:
        del token
        self.menu_button = True

    def reset_menu(self) -> None:
        self.commands = ()
        self.menu_button = False

    async def send_message(
        self,
        token: str,
        chat_id: str,
        text: str,
        keyboard: list[list[dict[str, Any]]] | None = None,
    ) -> int | None:
        del token, keyboard
        self.messages.append((chat_id, text))
        return len(self.messages)

    async def edit_message(
        self,
        token: str,
        chat_id: str,
        message_id: int,
        text: str,
        keyboard: list[list[dict[str, Any]]] | None = None,
    ) -> None:
        del token, message_id, keyboard
        self.messages.append((chat_id, text))

    async def delete_message(self, token: str, chat_id: str, message_id: int) -> None:
        self.deleted_messages.append((token, chat_id, message_id))

    async def answer_callback(self, token: str, callback_id: str, text: str | None = None) -> None:
        del token, callback_id, text

    async def get_updates(self, token: str, offset: int) -> list[dict[str, Any]]:
        del token, offset
        return []

    async def send_document(
        self, token: str, chat_id: str, filename: str, content: bytes, caption: str = ""
    ) -> None:
        self.documents.append((token, chat_id, filename, content, caption))

    async def download_file(self, token: str, file_id: str) -> bytes:
        del token
        return self.files.get(file_id, b"")


def box() -> SecretBox:
    return SecretBox(FernetKeyRing(SecretStr(Fernet.generate_key().decode())))


def inbox(db: DatabaseAccess, valkey: Redis) -> TelegramInbox:
    registry = CollectorRegistry()
    return TelegramInbox(
        db.transactions,
        EffectLedger(EffectKeyMetrics(registry)),
        DistributedLocks(valkey, KeyValueMetrics(registry)),
    )


def access(org: uuid.UUID, user: uuid.UUID) -> ApiAccess:
    return ApiAccess(
        org,
        user,
        AccountKind.SUPPLIER,
        Viewer(user_id=user, account_id=org),
    )


async def test_a_bot_connects_runs_a_command_and_disconnects(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis
) -> None:
    supplier = await seed_supplier(db, (row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),))
    owner = await fetch_value(
        run_slot.claimed.connection,
        "SELECT user_id FROM memberships WHERE org_id = %s",
        (str(supplier),),
    )
    user = UUID(str(owner))
    ports = PortDirectory()
    ports.install(
        [
            OPEN_CATALOG.bind(
                OpenCatalogService(db.transactions, EventOutbox(EventTypes(CATALOG_EVENTS)))
            ),
            PUBLIC_ACCOUNT_READER.bind(AccountDirectory()),
            ACCOUNT_READER.bind(AccountDirectory()),
        ]
    )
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
    facts = await service.connect(
        access(supplier, user),
        TelegramDraft(TOKEN, "42", [WebhookEvent.ORDER_CREATED], TelegramMode.WEBHOOK),
    )

    assert facts.status == "active"
    assert facts.bot_username == "shop_bot"
    assert bot.webhook is not None
    assert bot.webhook[1].endswith(f"/v1/telegram/webhook/{supplier}")
    assert bot.commands is not None
    assert [command.command for command in bot.commands] == ["start", "price", "stock", "orders"]
    assert bot.menu_button is True
    with pytest.raises(AppError) as wrong:
        await service.handle_webhook(
            supplier, "wrong", {"update_id": 1, "message": {"chat": {"id": 42}}}
        )
    await service.handle_webhook(
        supplier,
        bot.webhook[2],
        {
            "update_id": 2,
            "message": {
                "chat": {"id": 42, "type": "private"},
                "from": {"id": 7},
                "text": "/price APL-15 70000",
            },
        },
    )
    bot.reset_menu()
    await service.sender.sync_menu(supplier)
    assert bot.commands is not None
    assert [command.command for command in bot.commands] == ["start", "price", "stock", "orders"]
    assert bot.menu_button is True
    disconnected = await service.disconnect(access(supplier, user))

    assert wrong.value.code == "telegram_secret_invalid"
    assert bot.messages
    assert bot.messages[0][0] == "42"
    assert "цена" in bot.messages[0][1]
    assert disconnected.status == "disconnected"
    assert bot.deleted is True


class StoreOrders:
    """The open order port a command asks with the account kind it was given."""

    def __init__(self) -> None:
        self.kinds: list[str] = []

    async def list(self, org_id: object, kind: str, filters: object) -> OpenOrderPage:
        del org_id, filters
        self.kinds.append(kind)
        return OpenOrderPage((), None)


async def test_commands_follow_the_account_kind() -> None:
    orders = StoreOrders()
    ports = PortDirectory()
    ports.install([OPEN_ORDERS.bind(cast("OpenOrders", orders))])
    commands = TelegramCommands(ports)
    org, user = uuid.uuid4(), uuid.uuid4()

    supplier_orders = await commands.execute(
        CommandRequest(org, user, "/orders", 1, "bot", AccountKind.SUPPLIER)
    )
    store_price = await commands.execute(
        CommandRequest(org, user, "/price A-1 100", 2, "bot", AccountKind.STORE)
    )
    store_help = await commands.execute(
        CommandRequest(org, user, "/help", 3, "bot", AccountKind.STORE)
    )

    assert orders.kinds == ["supplier"]
    assert supplier_orders == "Заказов нет"
    assert "только поставщику" in store_price
    assert "/sale" in store_help
    assert [item.command for item in staff_commands(AccountKind.STORE)] == [
        "start",
        "orders",
        "sale",
    ]


async def test_the_playground_runs_a_read_and_writes_the_log(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    supplier = await seed_supplier(db, (row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),))
    user = uuid.uuid4()
    ports = PortDirectory()
    ports.install([OPEN_CATALOG.bind(OpenCatalogService(db.transactions, catalog_outbox()))])
    keys = ApiKeys(db.transactions)
    key = await keys.create(access(supplier, user), KeyDraft("ERP", [ApiScope.CATALOG_READ]))
    logs = ApiLogs(db.transactions)
    playground = Playground(db.transactions, ports, logs)
    facts = await playground.run(
        access(supplier, user), key.id, "/v1/open/catalog/products?limit=5"
    )
    page = await logs.page(access(supplier, user), key_id=key.id)

    assert facts.status == 200
    assert isinstance(facts.body, dict)
    assert facts.body["items"][0]["sku"] == "APL-15"
    assert page.items[0].status == 200
    assert page.items[0].path == "/v1/open/catalog/products"
