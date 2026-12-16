"""Finding, registering and updating the Telegram person behind a showcase conversation."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.shop_bot.contracts.bot import BotUser
from gorbusha.features.shop_bot.infrastructure.records import ShopCustomer


@dataclass(frozen=True, slots=True)
class CustomerFacts:
    id: UUID
    telegram_user_id: int
    first_name: str
    phone: str | None
    ai_consented: bool = False
    username: str | None = None
    name: str = ""
    address: str = ""

    @property
    def complete(self) -> bool:
        return bool(
            self.name.strip()
            and (self.username or "").strip()
            and (self.phone or "").strip()
            and self.address.strip()
        )


class ShopCustomers:
    """One customer row per account and Telegram user."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def touch(self, account_id: UUID, user: BotUser) -> CustomerFacts:
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            row = await session.scalar(
                select(ShopCustomer).where(
                    ShopCustomer.account_id == account_id,
                    ShopCustomer.telegram_user_id == user.id,
                )
            )
            if row is None:
                row = _created(account_id, user, now)
                session.add(row)
            else:
                _refreshed(row, user, now)
            await session.flush()
            return _facts(row)

    async def get(self, account_id: UUID, customer_id: UUID) -> CustomerFacts | None:
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            row = await session.get(ShopCustomer, customer_id)
        if row is None or row.account_id != account_id:
            return None
        return _facts(row)

    async def update_profile(
        self, account_id: UUID, customer_id: UUID, values: Mapping[str, str]
    ) -> CustomerFacts | None:
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            row = await session.get(ShopCustomer, customer_id)
            if row is None or row.account_id != account_id:
                return None
            if "name" in values:
                row.name = values["name"].strip()[:120]
            if "username" in values:
                row.username = values["username"].strip().lstrip("@")[:64] or None
            if "phone" in values:
                row.phone = values["phone"].strip()[:32]
            if "address" in values:
                row.address = values["address"].strip()[:500]
            row.updated_at = datetime.now(UTC)
            await session.flush()
            return _facts(row)

    async def set_phone(self, account_id: UUID, customer_id: UUID, phone: str) -> None:
        await self.update_profile(account_id, customer_id, {"phone": phone})

    async def consent_ai(self, account_id: UUID, customer_id: UUID) -> None:
        """Record the buyer's consent to the cross-border AI call."""
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            row = await session.get(ShopCustomer, customer_id)
            if row is not None and row.account_id == account_id:
                row.ai_consent_at = datetime.now(UTC)
                row.updated_at = datetime.now(UTC)


def _telegram_name(user: BotUser) -> str:
    return " ".join(part for part in (user.first_name or "", user.last_name or "") if part.strip())[
        :120
    ]


def _created(account_id: UUID, user: BotUser, now: datetime) -> ShopCustomer:
    return ShopCustomer(
        id=new_id(),
        account_id=account_id,
        telegram_user_id=user.id,
        username=(user.username or "")[:64] or None,
        first_name=(user.first_name or "")[:120],
        last_name=(user.last_name or "")[:120] or None,
        name=_telegram_name(user),
        created_at=now,
        updated_at=now,
    )


def _refreshed(row: ShopCustomer, user: BotUser, now: datetime) -> None:
    if user.username and not row.username:
        row.username = user.username[:64]
    row.first_name = (user.first_name or "")[:120]
    row.last_name = (user.last_name or "")[:120] or None
    if not row.name:
        row.name = _telegram_name(user)
    row.updated_at = now


def _facts(row: ShopCustomer) -> CustomerFacts:
    return CustomerFacts(
        id=row.id,
        telegram_user_id=row.telegram_user_id,
        first_name=row.first_name,
        phone=row.phone,
        ai_consented=row.ai_consent_at is not None,
        username=row.username,
        name=row.name,
        address=row.address,
    )
