"""The account's Telegram bot and its webhook (G5.6)."""

from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.telegram import (
    Telegram,
    TelegramDraft,
    TelegramFacts,
)
from gorbusha.features.api_access.channels.http.access import ApiAccess, require_team
from gorbusha.features.api_access.domain.keys import TelegramMode, WebhookEvent


class TelegramIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bot_token: Annotated[str, Field(min_length=1, max_length=200)]
    chat_id: Annotated[str, Field(min_length=1, max_length=64)]
    events: Annotated[list[WebhookEvent], Field(min_length=1, max_length=10)]
    mode: TelegramMode = TelegramMode.WEBHOOK


class TelegramPauseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paused: bool


class TelegramOut(BaseModel):
    status: str
    bot_username: str | None
    bot_token_prefix: str | None
    webhook_url: str
    webhook_secret_prefix: str | None
    chat_id: str | None
    events: list[str]
    last_update_at: datetime | None
    mode: str


def telegram_out(facts: TelegramFacts) -> TelegramOut:
    return TelegramOut(
        status=facts.status,
        bot_username=facts.bot_username,
        bot_token_prefix=facts.bot_token_prefix,
        webhook_url=facts.webhook_url,
        webhook_secret_prefix=facts.webhook_secret_prefix,
        chat_id=facts.chat_id,
        events=list(facts.events),
        last_update_at=facts.last_update_at,
        mode=facts.mode,
    )


def build_telegram_router(
    telegram: Telegram, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    router = APIRouter(prefix="/v1/api-access/{account}/telegram", tags=["api-access"])
    dependency = require_team(transactions, ports)

    @router.get("")
    async def read_telegram(
        access: Annotated[ApiAccess, Depends(dependency)],
    ) -> TelegramOut:
        return telegram_out(await telegram.get(access))

    @router.put("")
    async def connect_telegram(
        access: Annotated[ApiAccess, Depends(dependency)], body: TelegramIn
    ) -> TelegramOut:
        return telegram_out(
            await telegram.connect(
                access,
                TelegramDraft(body.bot_token, body.chat_id, body.events, body.mode),
            )
        )

    @router.patch("")
    async def pause_telegram(
        access: Annotated[ApiAccess, Depends(dependency)], body: TelegramPauseIn
    ) -> TelegramOut:
        return telegram_out(await telegram.pause(access, paused=body.paused))

    @router.delete("")
    async def disconnect_telegram(
        access: Annotated[ApiAccess, Depends(dependency)],
    ) -> TelegramOut:
        return telegram_out(await telegram.disconnect(access))

    return router


def build_telegram_webhook_router(telegram: Telegram) -> APIRouter:
    """The public Bot API callback; the secret header is the only authentication."""
    router = APIRouter(prefix="/v1/telegram", tags=["telegram"])

    @router.post("/webhook/{account}")
    async def webhook(
        account: UUID,
        update: dict[str, Any],
        secret: Annotated[str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")] = None,
    ) -> Response:
        await telegram.handle_webhook(account, secret, update)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    return router
