"""The store's goods chosen by how they sell (LEO-engine, stage 4)."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.domain.pace import (
    PACE_DAYS,
    PacedItem,
    Selling,
    paced,
    running_out,
    unsold,
)
from gorbusha.features.inventory.domain.products import AssortmentItem, normalize_sku
from gorbusha.features.sales.contracts.inventory import STORE_SALES


@dataclass(frozen=True, slots=True)
class PaceWindows:
    """The business days the pace and the wanted silence were counted over."""

    pace_from: date
    today: date
    unsold_since: date | None


class GoodsPace:
    """Reads the paid sales of a store and picks its goods by them."""

    def __init__(
        self, transactions: Transactions, ports: PortDirectory, business: BusinessCalendar
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._business = business

    async def pick(
        self,
        org_id: UUID,
        items: list[AssortmentItem],
        *,
        runs_out_days: int | None,
        unsold_days: int | None,
    ) -> tuple[tuple[PacedItem, ...], PaceWindows]:
        """The goods that run out within the days, or have not sold for them."""
        today = self._business.date_of(datetime.now(UTC))
        since = today - timedelta(days=PACE_DAYS - 1)
        goods = paced(items, await self._selling(org_id, since))
        silent = None if unsold_days is None else today - timedelta(days=unsold_days - 1)
        if silent is not None:
            goods = unsold(goods, silent)
        if runs_out_days is not None:
            goods = running_out(goods, runs_out_days)
        return goods, PaceWindows(since, today, silent)

    def day_of(self, moment: datetime) -> date:
        """The business day of a moment."""
        return self._business.date_of(moment)

    async def _selling(self, org_id: UUID, since: date) -> dict[str, Selling]:
        scope = TenancyScope(org_id=org_id)
        async with self._transactions.begin(scope, read_only=True) as session:
            lines = await self._ports.get(STORE_SALES).pace(
                session, org_id, self._business.midnight(since)
            )
        return {
            normalize_sku(line.sku): Selling(line.recent, self._business.date_of(line.last_sold_at))
            for line in lines
        }
