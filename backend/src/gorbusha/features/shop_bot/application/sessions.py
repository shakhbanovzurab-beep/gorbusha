"""The checkout step of one buyer; kept in PostgreSQL so a restart loses nothing."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.shop_bot.infrastructure.records import ShopSession


@dataclass(frozen=True, slots=True)
class SessionFacts:
    state: str
    payload: dict[str, object]


class ShopSessions:
    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def get(self, account_id: UUID, telegram_user_id: int) -> SessionFacts | None:
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            row = await session.get(ShopSession, (account_id, telegram_user_id))
        return None if row is None else SessionFacts(row.state, dict(row.payload))

    async def set(
        self,
        account_id: UUID,
        telegram_user_id: int,
        state: str,
        payload: dict[str, object] | None = None,
    ) -> None:
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            row = await session.get(ShopSession, (account_id, telegram_user_id))
            if row is None:
                row = ShopSession(
                    account_id=account_id,
                    telegram_user_id=telegram_user_id,
                    state=state,
                    payload=payload or {},
                    updated_at=datetime.now(UTC),
                )
                session.add(row)
            else:
                row.state = state
                row.payload = payload or {}
                row.updated_at = datetime.now(UTC)

    async def clear(self, account_id: UUID, telegram_user_id: int) -> None:
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            row = await session.get(ShopSession, (account_id, telegram_user_id))
            if row is not None:
                await session.delete(row)
