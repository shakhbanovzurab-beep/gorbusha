"""The operator's ecosystem dashboard read from the EU projection (G6.4)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.analytics.application.ecosystem_metrics import (
    finance_of,
    leo_of,
    previous_of,
    storage_of,
    store_rows_of,
    supplier_rows_of,
)
from gorbusha.features.analytics.domain.windows import EcosystemPeriod, ecosystem_window
from gorbusha.features.analytics.infrastructure.records import EcosystemDaily

STATUS_ORDER = ("sent", "processing", "packed", "shipped", "delivered", "cancelled")
TOP = 5
RECENT = 5

EMPTY_STORES = {"total": 0, "active": 0, "paused": 0, "pending": 0, "new_in_period": 0}
EMPTY_SUPPLIERS = {"total": 0, "verified": 0}
EMPTY_CATALOG = {
    "products": 0,
    "in_stock": 0,
    "out_of_stock": 0,
    "no_stock": 0,
    "suppliers": 0,
    "average_price": Decimal(),
    "categories": [],
}
EMPTY_ATTENTION = {
    "new_incoming": 0,
    "drafts": 0,
    "in_transit": 0,
    "out_of_stock": 0,
    "paused_stores": 0,
}


@dataclass(frozen=True, slots=True)
class EcosystemDashboard:
    """The operator's combined view of both homes for a period."""

    period: EcosystemPeriod
    since: date | None
    stores: dict[str, Any]
    suppliers: dict[str, Any]
    orders: dict[str, Any]
    catalog: dict[str, Any]
    top_stores: tuple[dict[str, Any], ...]
    top_suppliers: tuple[dict[str, Any], ...]
    attention: dict[str, int]
    recent: tuple[dict[str, Any], ...]
    finance: dict[str, Any]
    previous: dict[str, Any]
    leo: dict[str, Any]
    storage: dict[str, Any]
    supplier_rows: tuple[dict[str, Any], ...]
    store_rows: tuple[dict[str, Any], ...]
    series: tuple[dict[str, Any], ...]


class EcosystemDashboardReads:
    """Reads the operator's EU rows; nothing here crosses a tenant."""

    def __init__(self, transactions: HomeTransactions, business: BusinessCalendar) -> None:
        self._transactions = transactions
        self._business = business

    async def read(self, period: EcosystemPeriod, today: date | None = None) -> EcosystemDashboard:
        window = ecosystem_window(period, today or self._business.date_of(datetime.now(UTC)))
        async with self._transactions.begin(TenancyScope(Home.EU), read_only=True) as session:
            rows = list(
                await session.scalars(
                    select(EcosystemDaily)
                    .where(
                        EcosystemDaily.day >= window.start,
                        EcosystemDaily.day <= window.end,
                    )
                    .order_by(EcosystemDaily.day)
                )
            )
            previous_rows = (
                []
                if period is EcosystemPeriod.ALL
                else list(
                    await session.scalars(
                        select(EcosystemDaily)
                        .where(
                            EcosystemDaily.day >= window.previous_start,
                            EcosystemDaily.day <= window.previous_end,
                        )
                        .order_by(EcosystemDaily.day)
                    )
                )
            )
        latest = _latest(rows)
        return EcosystemDashboard(
            period=period,
            since=_since(period, window.start),
            stores=_stores(latest, rows),
            suppliers=_suppliers(latest),
            orders={
                "count": sum(row.orders for row in rows),
                "units": sum(row.units for row in rows),
                "amount": sum((row.amount for row in rows), Decimal()),
                "statuses": _statuses(rows),
                "recent": _recent(rows),
            },
            catalog=_catalog(latest),
            top_stores=_top(rows, "store_rows", "revenue"),
            top_suppliers=_top(rows, "supplier_rows", "amount"),
            attention=_attention(latest),
            recent=tuple(_recent(rows)),
            finance=finance_of(rows),
            previous=previous_of(previous_rows),
            leo=leo_of(rows),
            storage=storage_of(latest),
            supplier_rows=supplier_rows_of(rows),
            store_rows=store_rows_of(rows),
            series=tuple(_series(rows)),
        )


def _series(rows: Sequence[EcosystemDaily]) -> list[dict[str, Any]]:
    return [
        {
            "day": row.day,
            "orders": row.orders,
            "gmv": row.amount,
            "revenue": Decimal(str(row.metrics.get("sales_revenue", 0) or 0)),
            "sales": int(row.metrics.get("sales", 0) or 0),
            "leo_cost_usd": Decimal(str(row.metrics.get("leo_cost_usd", 0) or 0)),
            "storage_used": int(row.metrics.get("storage_used", 0) or 0),
        }
        for row in rows
    ]


def _latest(rows: Sequence[EcosystemDaily]) -> EcosystemDaily | None:
    return rows[-1] if rows else None


def _number(latest: EcosystemDaily | None, field: str) -> int:
    return 0 if latest is None else int(getattr(latest, field))


def _since(period: EcosystemPeriod, start: date) -> date | None:
    return None if period is EcosystemPeriod.ALL else start


def _stores(latest: EcosystemDaily | None, rows: Sequence[EcosystemDaily]) -> dict[str, Any]:
    return {
        "total": _number(latest, "stores"),
        "active": _number(latest, "active_stores"),
        "paused": _number(latest, "paused_stores"),
        "pending": _number(latest, "pending_stores"),
        "new_in_period": sum(row.new_stores for row in rows),
    }


def _suppliers(latest: EcosystemDaily | None) -> dict[str, Any]:
    return {
        "total": _number(latest, "suppliers"),
        "verified": _number(latest, "verified_suppliers"),
    }


def _catalog(latest: EcosystemDaily | None) -> dict[str, Any]:
    return {
        "products": _number(latest, "catalog_products"),
        "in_stock": _number(latest, "in_stock"),
        "out_of_stock": _number(latest, "out_of_stock"),
        "no_stock": _number(latest, "no_stock"),
        "suppliers": _number(latest, "suppliers"),
        "average_price": Decimal() if latest is None else latest.average_price,
        "categories": [] if latest is None else list(latest.categories),
    }


def _attention(latest: EcosystemDaily | None) -> dict[str, int]:
    detail = {} if latest is None else latest.attention_detail
    return {key: int(detail.get(key, value)) for key, value in EMPTY_ATTENTION.items()}


def _statuses(rows: Sequence[EcosystemDaily]) -> list[dict[str, Any]]:
    found: dict[str, list[Any]] = {}
    for row in rows:
        for item in row.status_rows:
            key = str(item["key"])
            bucket = found.setdefault(key, [0, 0.0])
            bucket[0] += int(item.get("count", 0))
            bucket[1] += float(item.get("amount", 0))
    return [
        {"key": status, "count": found.get(status, [0, 0.0])[0],
         "amount": Decimal(str(found.get(status, [0, 0.0])[1]))}
        for status in STATUS_ORDER
    ]  # fmt: skip


def _recent(rows: Sequence[EcosystemDaily]) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for row in rows:
        found.update({str(item["id"]): item for item in row.recent})
    return sorted(found.values(), key=lambda item: str(item["created_at"]), reverse=True)[:RECENT]


def _top(
    rows: Sequence[EcosystemDaily], field: str, amount_field: str
) -> tuple[dict[str, Any], ...]:
    found: dict[str, dict[str, Any]] = {}
    for row in rows:
        for item in getattr(row, field):
            key = str(item["id"])
            current = found.setdefault(key, {**item, amount_field: 0.0, "orders": 0})
            current["orders"] += int(item.get("orders", 0))
            current[amount_field] = current.get(amount_field, 0.0) + float(
                item.get(amount_field, 0)
            )
    return tuple(sorted(found.values(), key=lambda item: -item.get(amount_field, 0))[:TOP])
