"""Finding or creating the Telegram person behind a showcase conversation."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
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


class ShopCustomers:
    """One customer row per account and Telegram user."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def touch(self, home: Home, account_id: UUID, user: BotUser) -> CustomerFacts:
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            row = await session.scalar(
                select(ShopCustomer).where(
                    ShopCustomer.account_id == account_id,
                    ShopCustomer.telegram_user_id == user.id,
                )
            )
            if row is None:
                row = ShopCustomer(
                    id=new_id(),
                    account_id=account_id,
                    telegram_user_id=user.id,
                    username=(user.username or "")[:64] or None,
                    first_name=(user.first_name or "")[:120],
                    last_name=(user.last_name or "")[:120] or None,
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
            else:
                row.username = (user.username or "")[:64] or None
                row.first_name = (user.first_name or "")[:120]
                row.last_name = (user.last_name or "")[:120] or None
                row.updated_at = now
            await session.flush()
            return CustomerFacts(
                row.id,
                row.telegram_user_id,
                row.first_name,
                row.phone,
                row.ai_consent_at is not None,
            )

    async def set_phone(self, home: Home, account_id: UUID, customer_id: UUID, phone: str) -> None:
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            row = await session.get(ShopCustomer, customer_id)
            if row is not None and row.account_id == account_id:
                row.phone = phone[:32]
                row.updated_at = datetime.now(UTC)

    async def consent_ai(self, home: Home, account_id: UUID, customer_id: UUID) -> None:
        """Record the buyer's consent to the cross-border AI call."""
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            row = await session.get(ShopCustomer, customer_id)
            if row is not None and row.account_id == account_id:
                row.ai_consent_at = datetime.now(UTC)
                row.updated_at = datetime.now(UTC)
