"""Connecting a bot, its command webhook and the playground (G5.6-G5.7)."""

import uuid
from typing import Any, cast

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.keys import ApiKeys, KeyDraft
from gorbusha.features.api_access.application.logs import ApiLogs
from gorbusha.features.api_access.application.playground import Playground
from gorbusha.features.api_access.application.telegram import (
    Telegram,
    TelegramDraft,
    TelegramParts,
)
from gorbusha.features.api_access.application.telegram_commands import (
    CommandRequest,
    TelegramCommands,
)
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.domain.keys import (
    ApiScope,
    TelegramMode,
    WebhookEvent,
)
from gorbusha.features.api_access.infrastructure.secrets import SecretBox
from gorbusha.features.catalog.application.open_catalog import OpenCatalogService
from gorbusha.features.catalog.contracts.events import CATALOG_EVENTS
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.orders.contracts.open import OPEN_ORDERS, OpenOrderPage, OpenOrders
from gorbusha.features.workspaces.contracts import (
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    Viewer,
)
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.catalog.test_market import row, seed_supplier
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

TOKEN = "123456:abcdefghijklmnopqrstuvwxyzABCDEFGH"


class Bot:
    def __init__(self) -> None:
        self.webhook: tuple[str, str, str] | None = None
        self.messages: list[tuple[str, str]] = []
        self.deleted = False

    async def get_me(self, token: str) -> str:
        del token
        return "shop_bot"

    async def set_webhook(self, token: str, url: str, secret: str) -> None:
        self.webhook = (token, url, secret)

    async def delete_webhook(self, token: str) -> None:
        del token
        self.deleted = True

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
        del token, chat_id, message_id

    async def answer_callback(self, token: str, callback_id: str, text: str | None = None) -> None:
        del token, callback_id, text

    async def get_updates(self, token: str, offset: int) -> list[dict[str, Any]]:
        del token, offset
        return []


def box() -> SecretBox:
    return SecretBox(FernetKeyRing(SecretStr(Fernet.generate_key().decode())))


def access(org: uuid.UUID, user: uuid.UUID) -> ApiAccess:
    return ApiAccess(
        Home.RU,
        org,
        user,
        AccountKind.SUPPLIER,
        Viewer(user_id=user, account_id=org),
    )


async def test_a_bot_connects_runs_a_command_and_disconnects(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    supplier = await seed_supplier(homes, (row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),))
    user = uuid.uuid4()
    ports = PortDirectory()
    ports.install(
        [
            OPEN_CATALOG.bind(
                OpenCatalogService(homes.transactions, EventOutbox(EventTypes(CATALOG_EVENTS)))
            ),
            PUBLIC_ACCOUNT_READER.bind(AccountDirectory()),
        ]
    )
    bot = Bot()
    service = Telegram(
        TelegramParts(
            homes.transactions,
            bot,
            box(),
            TelegramCommands(ports),
            "https://gorbusha.example",
            ports,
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
    with pytest.raises(AppError) as wrong:
        await service.handle_webhook(
            supplier, "wrong", {"update_id": 1, "message": {"chat": {"id": 42}}}
        )
    await service.handle_webhook(
        supplier,
        bot.webhook[2],
        {
            "update_id": 2,
            "message": {"chat": {"id": 42}, "text": "/price APL-15 70000"},
        },
    )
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

    async def list(self, home: object, org_id: object, kind: str, filters: object) -> OpenOrderPage:
        del home, org_id, filters
        self.kinds.append(kind)
        return OpenOrderPage((), None)


async def test_commands_follow_the_account_kind() -> None:
    orders = StoreOrders()
    ports = PortDirectory()
    ports.install([OPEN_ORDERS.bind(cast("OpenOrders", orders))])
    commands = TelegramCommands(ports)
    home, org, user = Home.RU, uuid.uuid4(), uuid.uuid4()

    supplier_orders = await commands.execute(
        CommandRequest(home, org, user, "/orders", 1, "bot", AccountKind.SUPPLIER)
    )
    store_price = await commands.execute(
        CommandRequest(home, org, user, "/price A-1 100", 2, "bot", AccountKind.STORE)
    )
    store_help = await commands.execute(
        CommandRequest(home, org, user, "/help", 3, "bot", AccountKind.STORE)
    )

    assert orders.kinds == ["supplier"]
    assert supplier_orders == "Заказов нет"
    assert "только поставщику" in store_price
    assert "/sale" in store_help


async def test_the_playground_runs_a_read_and_writes_the_log(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    supplier = await seed_supplier(homes, (row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),))
    user = uuid.uuid4()
    ports = PortDirectory()
    ports.install([OPEN_CATALOG.bind(OpenCatalogService(homes.transactions))])
    keys = ApiKeys(homes.transactions)
    key = await keys.create(access(supplier, user), KeyDraft("ERP", [ApiScope.CATALOG_READ]))
    logs = ApiLogs(homes.transactions)
    playground = Playground(homes.transactions, ports, logs)
    facts = await playground.run(
        access(supplier, user), key.id, "/v1/open/catalog/products?limit=5"
    )
    page = await logs.page(access(supplier, user), key_id=key.id)

    assert facts.status == 200
    assert isinstance(facts.body, dict)
    assert facts.body["items"][0]["sku"] == "APL-15"
    assert page.items[0].status == 200
    assert page.items[0].path == "/v1/open/catalog/products"
