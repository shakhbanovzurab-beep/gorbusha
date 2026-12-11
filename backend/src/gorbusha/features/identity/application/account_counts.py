"""The platform's accounts, counted for the platform operator's Leo (agent plan AG-D5).

`users` is read in a platform transaction, as the admin's search reads it, and only
counted: by state, and the accounts registered in the last days.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.contracts.accounts import AccountTotals
from gorbusha.features.identity.infrastructure.records import User


class AccountCountsReader:
    """Counts the platform's accounts."""

    def __init__(
        self,
        transactions: Transactions,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._clock = clock

    async def counts(self, days: int) -> AccountTotals:
        """The accounts by state, and those registered in the last `days` days."""
        since = self._clock() - timedelta(days=days)
        async with self._transactions.begin(TenancyScope(), read_only=True) as session:
            states = await session.execute(select(User.state, func.count()).group_by(User.state))
            registered = await session.scalar(
                select(func.count()).select_from(User).where(User.created_at >= since)
            )
        by_state = {str(state): int(count) for state, count in states}
        return AccountTotals(by_state, int(registered or 0))
