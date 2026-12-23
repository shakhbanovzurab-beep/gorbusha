"""Telegram staff commands stay private to the connected chat and to a live member."""

import uuid
from typing import Any
from uuid import UUID

from redis.asyncio import Redis

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.access import ApiAccess
from gorbusha.features.api_access.application.telegram import Telegram, TelegramDraft
from gorbusha.features.api_access.application.telegram_commands import TelegramCommands
from gorbusha.features.api_access.application.telegram_sender import TelegramParts
from gorbusha.features.api_access.domain.keys import TelegramMode, WebhookEvent
from gorbusha.features.catalog.application.open_catalog import OpenCatalogService
from gorbusha.features.catalog.contracts.events import CATALOG_EVENTS
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    Viewer,
)
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.api_access.test_telegram import TOKEN, Bot, box, inbox
from tests.features.catalog.test_market import row, seed_supplier
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


def access(org: uuid.UUID, user: uuid.UUID) -> ApiAccess:
    return ApiAccess(org, user, AccountKind.SUPPLIER, Viewer(user_id=user, account_id=org))


async def test_a_group_update_and_a_removed_member_get_no_staff_reply(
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
            db.transactions, bot, box(), TelegramCommands(ports),
            "https://gorbusha.example", ports, inbox(db, valkey),
        )
    )  # fmt: skip
    await service.connect(
        access(supplier, user),
        TelegramDraft(TOKEN, "42", [WebhookEvent.ORDER_CREATED], TelegramMode.WEBHOOK),
    )
    assert bot.webhook is not None
    secret = bot.webhook[2]

    async def update(number: int, text: str, *, chat_type: str = "private") -> None:
        await service.handle_webhook(
            supplier,
            secret,
            {
                "update_id": number,
                "message": {
                    "chat": {"id": 42, "type": chat_type},
                    "from": {"id": 7},
                    "text": text,
                },
            },
        )

    await update(2, "/price APL-15 70000")
    replied = len(bot.messages)
    await update(3, "/price APL-15 70000", chat_type="group")
    after_group = len(bot.messages)
    await run_slot.claimed.connection.execute(
        "UPDATE memberships SET state = 'hidden' WHERE org_id = %s AND user_id = %s",
        (str(supplier), str(user)),
    )
    await update(4, "/price APL-15 70000")
    remembered: Any = await fetch_value(
        run_slot.claimed.connection,
        "SELECT last_update_id FROM telegram_connections WHERE account_id = %s",
        (str(supplier),),
    )

    assert (replied, after_group, len(bot.messages)) == (1, 1, 1)
    assert remembered == 4
