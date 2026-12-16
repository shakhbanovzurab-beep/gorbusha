"""The account's storefront settings: open it, describe it, name the manager contact."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.shop_bot.contracts.bot import BOT_SENDER
from gorbusha.features.shop_bot.domain.shop import TELEGRAM_USERNAME
from gorbusha.features.shop_bot.infrastructure.records import ShopSettings

MAX_TITLE = 120
MAX_DESCRIPTION = 2000
MAX_TERMS = 1000
MAX_PHONE = 32


@dataclass(frozen=True, slots=True)
class SettingsFacts:
    enabled: bool
    title: str
    description: str
    manager_username: str | None
    contact_phone: str
    payment_terms: str
    delivery_terms: str


@dataclass(frozen=True, slots=True)
class SettingsPatch:
    """Only the fields the cabinet sent; `None` leaves a field unchanged."""

    enabled: bool | None = None
    title: str | None = None
    description: str | None = None
    manager_username: str | None = None
    contact_phone: str | None = None
    payment_terms: str | None = None
    delivery_terms: str | None = None
    clear_manager: bool = False


class ShopSettingsService:
    """Reads defaults for an account that has not opened its showcase yet."""

    def __init__(self, transactions: Transactions, ports: PortDirectory | None = None) -> None:
        self._transactions = transactions
        self._ports = ports

    async def get(self, session: AsyncSession, account_id: UUID) -> SettingsFacts:
        row = await session.get(ShopSettings, account_id)
        return _facts(row)

    async def read(self, account_id: UUID) -> SettingsFacts:
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            return await self.get(session, account_id)

    async def write(self, account_id: UUID, patch: SettingsPatch) -> SettingsFacts:
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            row = await session.get(ShopSettings, account_id, with_for_update=True)
            was_enabled = row.enabled if row is not None else False
            if row is None:
                row = ShopSettings(account_id=account_id, created_at=now, updated_at=now)
                session.add(row)
            _apply(row, patch, now)
            await session.flush()
            facts = _facts(row)
        if self._ports is not None and facts.enabled != was_enabled:
            await self._ports.get(BOT_SENDER).sync_menu(account_id)
        return facts

    async def enabled(self, account_id: UUID) -> bool:
        return (await self.read(account_id)).enabled


def _apply(row: ShopSettings, patch: SettingsPatch, now: datetime) -> None:
    if patch.enabled is not None:
        row.enabled = patch.enabled
    _texts(row, patch)
    _manager(row, patch)
    row.updated_at = now
    if row.enabled and not row.manager_username:
        raise AppError("shop_manager_username_required", HTTPStatus.UNPROCESSABLE_ENTITY)


def _texts(row: ShopSettings, patch: SettingsPatch) -> None:
    for value, attribute, limit in (
        (patch.title, "title", MAX_TITLE),
        (patch.description, "description", MAX_DESCRIPTION),
        (patch.contact_phone, "contact_phone", MAX_PHONE),
        (patch.payment_terms, "payment_terms", MAX_TERMS),
        (patch.delivery_terms, "delivery_terms", MAX_TERMS),
    ):
        if value is not None:
            setattr(row, attribute, _short(value, limit, attribute))


def _manager(row: ShopSettings, patch: SettingsPatch) -> None:
    if patch.manager_username is not None:
        row.manager_username = _username(patch.manager_username)
    if patch.clear_manager:
        row.manager_username = None


def _username(value: str) -> str:
    text = value.strip()
    if text.startswith("@"):
        text = text[1:]
    for prefix in ("https://t.me/", "http://t.me/", "t.me/", "telegram.me/"):
        if text.casefold().startswith(prefix):
            text = text[len(prefix) :]
            break
    text = text.split("?", 1)[0].strip("/")
    if not TELEGRAM_USERNAME.fullmatch(text):
        raise AppError("shop_manager_username_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return text


def _short(value: str, limit: int, field: str) -> str:
    text = value.strip()
    if len(text) > limit:
        raise AppError(
            f"shop_{field}_too_long", HTTPStatus.UNPROCESSABLE_ENTITY, params={"limit": limit}
        )
    return text


def _facts(row: ShopSettings | None) -> SettingsFacts:
    if row is None:
        return SettingsFacts(
            enabled=False,
            title="",
            description="",
            manager_username=None,
            contact_phone="",
            payment_terms="",
            delivery_terms="",
        )
    return SettingsFacts(
        enabled=row.enabled,
        title=row.title,
        description=row.description,
        manager_username=row.manager_username,
        contact_phone=row.contact_phone,
        payment_terms=row.payment_terms,
        delivery_terms=row.delivery_terms,
    )
