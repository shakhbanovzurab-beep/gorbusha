"""Connecting a bot and running its webhook or polling loop (G5.6)."""

import asyncio
import hmac
import secrets
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

from sqlalchemy import select, text

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home, active_homes
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.telegram_commands import (
    CommandRequest,
    TelegramCommands,
)
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.domain.keys import (
    TelegramMode,
    WebhookEvent,
)
from gorbusha.features.api_access.infrastructure.records import TelegramConnectionRecord
from gorbusha.features.api_access.infrastructure.secrets import SecretBox
from gorbusha.features.api_access.infrastructure.telegram import (
    TelegramBot,
    TelegramRefusedError,
)
from gorbusha.features.shop_bot.contracts.bot import (
    SHOP_BOT,
    BotKeyboard,
    BotTarget,
    BotUpdate,
    BotUser,
)
from gorbusha.features.workspaces.contracts import (
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    AccountStatus,
    PublicAccount,
)

LOOKUP = text(
    "SELECT account_id, status, bot_username, token_ciphertext, "
    "webhook_secret_ciphertext, chat_id, events, mode, created_by, last_update_id "
    "FROM api_access_telegram_by_account(:account_id)"
)
# Задачи удаления подсказок держим до конца, иначе сборщик может отменить их на полпути.
_NOTIFICATIONS: set[asyncio.Task[None]] = set()


@dataclass(frozen=True, slots=True)
class TelegramDraft:
    bot_token: str
    chat_id: str
    events: list[WebhookEvent]
    mode: TelegramMode


@dataclass(frozen=True, slots=True)
class TelegramFacts:
    status: str
    bot_username: str | None
    bot_token_prefix: str | None
    webhook_url: str
    webhook_secret_prefix: str | None
    chat_id: str | None
    events: tuple[str, ...]
    last_update_at: datetime | None
    mode: str


@dataclass(frozen=True, slots=True)
class _Found:
    home: Home
    row: dict[str, Any]


@dataclass(frozen=True, slots=True)
class TelegramParts:
    """What the Telegram service reads and calls."""

    transactions: HomeTransactions
    bot: TelegramBot
    secrets: SecretBox
    commands: TelegramCommands
    public_base: str
    ports: PortDirectory


class Telegram:
    """One bot per account, encrypted at rest and paused without disconnecting."""

    def __init__(
        self,
        parts: TelegramParts,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = parts.transactions
        self._bot = parts.bot
        self._secrets = parts.secrets
        self._commands = parts.commands
        self._base = parts.public_base.rstrip("/")
        self._ports = parts.ports
        self._clock = clock

    async def get(self, access: ApiAccess) -> TelegramFacts:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id), read_only=True
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
        return _facts(row, access.account_id, self._base)

    async def connect(self, access: ApiAccess, draft: TelegramDraft) -> TelegramFacts:
        token = draft.bot_token.strip()
        if not 1 <= len(token) <= 200 or ":" not in token:
            raise AppError("telegram_token_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        if not draft.chat_id.strip() or len(draft.chat_id) > 64:
            raise AppError("telegram_chat_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        if not draft.events:
            raise AppError("telegram_events_required", HTTPStatus.UNPROCESSABLE_ENTITY)
        try:
            username = await self._bot.get_me(token)
        except TelegramRefusedError as error:
            raise AppError("telegram_token_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        secret = secrets.token_urlsafe(32)
        url = f"{self._base}/v1/telegram/webhook/{access.account_id}"
        try:
            if draft.mode is TelegramMode.WEBHOOK:
                await self._bot.set_webhook(token, url, secret)
            else:
                await self._bot.delete_webhook(token)
        except TelegramRefusedError as error:
            raise AppError("telegram_unavailable", HTTPStatus.SERVICE_UNAVAILABLE) from error
        now = self._clock()
        cipher = self._secrets.encrypt(token)
        secret_cipher = self._secrets.encrypt(secret)
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
            if row is None:
                row = TelegramConnectionRecord(account_id=access.account_id)
                session.add(row)
            row.status = "active"
            row.bot_username = username
            row.token_ciphertext = cipher
            row.token_prefix = f"{token[:4]}…"
            row.webhook_secret_ciphertext = secret_cipher
            row.webhook_secret_prefix = f"{secret[:8]}…"
            row.chat_id = draft.chat_id.strip()
            row.events = [event.value for event in draft.events]
            row.mode = draft.mode.value
            row.created_by = access.user_id
            row.updated_at = now
        return await self.get(access)

    async def pause(self, access: ApiAccess, *, paused: bool) -> TelegramFacts:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
            if row is None or row.status == "disconnected":
                raise AppError("telegram_not_connected", HTTPStatus.CONFLICT)
            row.status = "paused" if paused else "active"
            row.updated_at = self._clock()
        return await self.get(access)

    async def disconnect(self, access: ApiAccess) -> TelegramFacts:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id), read_only=True
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
            token = self._token(row)
        if token is not None:
            with suppress(TelegramRefusedError):
                await self._bot.delete_webhook(token)
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
            if row is not None:
                row.status = "disconnected"
                row.bot_username = None
                row.token_ciphertext = None
                row.token_prefix = None
                row.webhook_secret_ciphertext = None
                row.webhook_secret_prefix = None
                row.chat_id = None
                row.events = []
                row.updated_at = self._clock()
        return await self.get(access)

    async def handle_webhook(
        self, account_id: UUID, provided_secret: str | None, update: dict[str, Any]
    ) -> None:
        found = await self._find(account_id)
        if found is None:
            return
        row = found.row
        stored = row["webhook_secret_ciphertext"]
        if stored is None or provided_secret is None:
            raise AppError("telegram_secret_invalid", HTTPStatus.UNAUTHORIZED)
        if not hmac.compare_digest(self._secrets.decrypt(stored), provided_secret):
            raise AppError("telegram_secret_invalid", HTTPStatus.UNAUTHORIZED)
        if row["status"] != "active":
            return
        await self._update(found.home, row, update)

    async def poll(self, home: Home) -> int:
        async with self._transactions.begin(
            TenancyScope(home), read_only=True, sweep=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(TelegramConnectionRecord).where(
                        TelegramConnectionRecord.status == "active",
                        TelegramConnectionRecord.mode == "polling",
                    )
                )
            )
        seen = 0
        for row in rows:
            token = self._token(row)
            if token is None:
                continue
            try:
                updates = await self._bot.get_updates(token, int(row.last_update_id) + 1)
            except TelegramRefusedError:
                continue
            for update in updates:
                await self._update(home, _row_dict(row), update)
                seen += 1
        return seen

    async def _update(self, home: Home, row: dict[str, Any], update: dict[str, Any]) -> None:
        update_id = update.get("update_id")
        if not isinstance(update_id, int) or update_id <= int(row["last_update_id"]):
            return
        parsed = _bot_update(update)
        if parsed is None:
            return
        org_id = row["account_id"]
        user_id = row["created_by"]
        token = self._token_from_dict(row)
        if token is None:
            return
        for shop in self._ports.all(SHOP_BOT):
            if await shop.handle(home, org_id, parsed, self):
                await self._remember(home, org_id, update_id)
                return
        if user_id is None or str(parsed.chat_id) != row["chat_id"] or parsed.text is None:
            await self._remember(home, org_id, update_id)
            return
        kind = await self._kind(home, org_id)
        if kind is None:
            await self._remember(home, org_id, update_id)
            return
        reply = await self._commands.execute(
            CommandRequest(
                home,
                org_id,
                user_id,
                parsed.text,
                update_id,
                row["bot_username"] or "telegram_bot",
                kind,
            )
        )
        with suppress(TelegramRefusedError):
            await self._bot.send_message(token, str(parsed.chat_id), reply)
        await self._remember(home, org_id, update_id)

    async def send(
        self,
        target: BotTarget,
        text: str,
        keyboard: BotKeyboard = (),
    ) -> int | None:
        found = await self._find(target.account_id)
        if found is None:
            return None
        token = self._token_from_dict(found.row)
        if token is None:
            return None
        with suppress(TelegramRefusedError):
            return await self._bot.send_message(
                token, str(target.chat_id), text, _keyboard(keyboard)
            )
        return None

    async def notify(self, target: BotTarget, text: str) -> None:
        found = await self._find(target.account_id)
        if found is None:
            return
        token = self._token_from_dict(found.row)
        if token is None:
            return
        chat_id = str(target.chat_id)
        try:
            message_id = await self._bot.send_message(token, chat_id, text)
        except TelegramRefusedError:
            return
        if message_id is None:
            return
        task = asyncio.create_task(self._remove_notice(token, chat_id, message_id, seconds=1))
        _NOTIFICATIONS.add(task)
        task.add_done_callback(_NOTIFICATIONS.discard)

    async def _remove_notice(
        self, token: str, chat_id: str, message_id: int, *, seconds: float
    ) -> None:
        await asyncio.sleep(seconds)
        with suppress(TelegramRefusedError):
            await self._bot.delete_message(token, chat_id, message_id)

    async def edit(
        self,
        target: BotTarget,
        message_id: int,
        text: str,
        keyboard: BotKeyboard = (),
    ) -> None:
        found = await self._find(target.account_id)
        if found is None:
            return
        token = self._token_from_dict(found.row)
        if token is None:
            return
        with suppress(TelegramRefusedError):
            await self._bot.edit_message(
                token, str(target.chat_id), message_id, text, _keyboard(keyboard)
            )

    async def answer(self, target: BotTarget, callback_id: str, text: str | None = None) -> None:
        found = await self._find(target.account_id)
        if found is None:
            return
        token = self._token_from_dict(found.row)
        if token is None:
            return
        with suppress(TelegramRefusedError):
            await self._bot.answer_callback(token, callback_id, text)

    async def _remember(self, home: Home, org_id: UUID, update_id: int) -> None:
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            record = await session.get(TelegramConnectionRecord, org_id)
            if record is not None:
                record.last_update_id = update_id
                record.last_update_at = self._clock()

    async def _kind(self, home: Home, account_id: UUID) -> AccountKind | None:
        """The account kind a command may act for; a frozen account gets none."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            account: PublicAccount | None = await self._ports.get(
                PUBLIC_ACCOUNT_READER
            ).public_account(session, account_id)
        if account is None or account.status is not AccountStatus.ACTIVE:
            return None
        return account.kind

    async def _find(self, account_id: UUID) -> _Found | None:
        for home in active_homes():
            async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
                row = (
                    (await session.execute(LOOKUP, {"account_id": account_id}))
                    .mappings()
                    .one_or_none()
                )
            if row is not None:
                return _Found(home, dict(row))
        return None

    def _token(self, row: TelegramConnectionRecord | None) -> str | None:
        if row is None or row.token_ciphertext is None:
            return None
        return self._secrets.decrypt(row.token_ciphertext)

    def _token_from_dict(self, row: dict[str, Any]) -> str | None:
        cipher = row.get("token_ciphertext")
        return None if cipher is None else self._secrets.decrypt(cipher)


def _row_dict(row: TelegramConnectionRecord) -> dict[str, Any]:
    return {
        "account_id": row.account_id,
        "status": row.status,
        "bot_username": row.bot_username,
        "token_ciphertext": row.token_ciphertext,
        "webhook_secret_ciphertext": row.webhook_secret_ciphertext,
        "chat_id": row.chat_id,
        "events": row.events,
        "mode": row.mode,
        "created_by": row.created_by,
        "last_update_id": row.last_update_id,
    }


def _bot_update(update: dict[str, Any]) -> BotUpdate | None:
    update_id = update.get("update_id")
    if not isinstance(update_id, int):
        return None
    callback = update.get("callback_query")
    if isinstance(callback, dict):
        message = _dict(callback.get("message"))
        chat = _dict(message.get("chat"))
        user = _dict(callback.get("from"))
        if not isinstance(chat.get("id"), int) or not isinstance(user.get("id"), int):
            return None
        data = callback.get("data")
        return BotUpdate(
            update_id=update_id,
            chat_id=chat["id"],
            chat_type=str(chat.get("type", "")),
            user=_user(user),
            callback_id=str(callback.get("id", "")),
            callback_data=data if isinstance(data, str) else None,
            message_id=message.get("message_id")
            if isinstance(message.get("message_id"), int)
            else None,
        )
    incoming = update.get("message")
    if not isinstance(incoming, dict):
        return None
    chat = _dict(incoming.get("chat"))
    user = _dict(incoming.get("from"))
    contact = _dict(incoming.get("contact"))
    if not isinstance(chat.get("id"), int):
        return None
    if not isinstance(user.get("id"), int):
        user = {"id": chat["id"]}
    text = incoming.get("text")
    phone = contact.get("phone_number")
    return BotUpdate(
        update_id=update_id,
        chat_id=chat["id"],
        chat_type=str(chat.get("type", "")),
        user=_user(user),
        text=text if isinstance(text, str) else None,
        phone=phone if isinstance(phone, str) else None,
    )


def _dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _user(value: dict[str, Any]) -> BotUser:
    username = value.get("username")
    last_name = value.get("last_name")
    first_name = value.get("first_name")
    language = value.get("language_code")
    return BotUser(
        id=int(value["id"]),
        username=username if isinstance(username, str) else None,
        first_name=first_name if isinstance(first_name, str) else "",
        last_name=last_name if isinstance(last_name, str) else None,
        language_code=language if isinstance(language, str) else None,
    )


def _keyboard(keyboard: BotKeyboard) -> list[list[dict[str, Any]]]:
    rows: list[list[dict[str, Any]]] = []
    for row in keyboard:
        buttons: list[dict[str, Any]] = []
        for button in row:
            value: dict[str, Any] = {"text": button.text[:64]}
            if button.data is not None:
                value["callback_data"] = button.data[:64]
            if button.url is not None:
                value["url"] = button.url
            if button.request_contact:
                value["request_contact"] = True
            buttons.append(value)
        if buttons:
            rows.append(buttons)
    return rows


def _facts(row: TelegramConnectionRecord | None, account_id: UUID, base: str) -> TelegramFacts:
    return TelegramFacts(
        status="disconnected" if row is None else row.status,
        bot_username=None if row is None else row.bot_username,
        bot_token_prefix=None if row is None else row.token_prefix,
        webhook_url=f"{base}/v1/telegram/webhook/{account_id}",
        webhook_secret_prefix=None if row is None else row.webhook_secret_prefix,
        chat_id=None if row is None else row.chat_id,
        events=() if row is None else tuple(row.events),
        last_update_at=None if row is None else row.last_update_at,
        mode="webhook" if row is None else row.mode,
    )
