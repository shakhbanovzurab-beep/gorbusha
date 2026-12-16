"""Rows and folding of the daily ecosystem projection (G6.4, ADR 0091)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.features.catalog.contracts.analytics import MarketSnapshot
from gorbusha.features.orders.contracts.analytics import OrderSnapshot
from gorbusha.features.workspaces.contracts import AccountFacts, AccountKind, AccountStatus

STATUS_ORDER = ("sent", "processing", "packed", "shipped", "delivered", "cancelled")
RECENT = 5
TOP = 5


@dataclass(slots=True)
class EcosystemDay:
    """The counts of a day, before they are finalized."""

    stores: int = 0
    suppliers: int = 0
    orders: int = 0
    units: int = 0
    amount: Decimal = Decimal()
    new_stores: int = 0
    active_stores: int = 0
    paused_stores: int = 0
    pending_stores: int = 0
    verified_suppliers: int = 0
    products: int = 0
    in_stock: int = 0
    out_of_stock: int = 0
    no_stock: int = 0
    average_price: Decimal = Decimal()
    categories: dict[str, int] = field(default_factory=dict)
    statuses: dict[str, list[Any]] = field(default_factory=dict)
    store_rows: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    supplier_rows: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    recent: list[dict[str, Any]] = field(default_factory=list)
    drafts: int = 0
    new_incoming: int = 0
    in_transit: int = 0
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class _Sources:
    """What the ports returned for the day."""

    day: date
    accounts: Sequence[AccountFacts]
    orders: Sequence[OrderSnapshot]
    market: MarketSnapshot
    products: Mapping[UUID, int]
    drafts: Mapping[UUID, int]
    sales: Mapping[UUID, Any]
    metrics: dict[str, Any]


def _projected(sources: _Sources, business: BusinessCalendar) -> EcosystemDay:
    metrics = EcosystemDay()
    by_id = {row.org_id: row for row in sources.accounts}
    _count_accounts(metrics, sources.accounts, sources.day, business)
    _catalog(metrics, sources.market)
    metrics.drafts = sum(sources.drafts.values())
    metrics.metrics = sources.metrics
    for org_id, totals in sources.sales.items():
        row = metrics.store_rows.setdefault(
            org_id, _account_row(by_id.get(org_id), org_id, org_id.hex)
        )
        row["sales"] = int(totals.count)
        row["sales_revenue"] = float(totals.revenue)
        row["sales_profit"] = float(totals.margin)
    for order in sources.orders:
        if not (order.store_deleted and order.supplier_deleted):
            _order(metrics, order)
        if not order.store_deleted:
            _store_row(metrics, by_id.get(order.store_org_id), order)
        if not order.supplier_deleted:
            _supplier_row(metrics, by_id.get(order.supplier_org_id), order, sources.products)
    metrics.recent.sort(key=lambda row: row["created_at"], reverse=True)
    del metrics.recent[RECENT:]
    return metrics


def _count_accounts(
    metrics: EcosystemDay,
    accounts: Sequence[AccountFacts],
    day: date,
    business: BusinessCalendar,
) -> None:
    stores = [row for row in accounts if row.kind is AccountKind.STORE]
    suppliers = [row for row in accounts if row.kind is AccountKind.SUPPLIER]
    metrics.stores = len(stores)
    metrics.suppliers = len(suppliers)
    metrics.new_stores = sum(1 for row in stores if _created_on(row, day, business))
    metrics.active_stores = sum(1 for row in stores if row.status is AccountStatus.ACTIVE)
    metrics.paused_stores = sum(1 for row in stores if row.status is AccountStatus.PAUSED)
    metrics.pending_stores = sum(1 for row in stores if row.status is AccountStatus.PENDING)
    metrics.verified_suppliers = sum(1 for row in suppliers if _verified(row))


def _created_on(account: AccountFacts, day: date, business: BusinessCalendar) -> bool:
    return account.created_at is not None and business.date_of(account.created_at) == day


def _verified(account: AccountFacts) -> bool:
    return account.supplier is not None and account.supplier.directory_status.value == "verified"


def _catalog(metrics: EcosystemDay, market: MarketSnapshot) -> None:
    metrics.products = market.products
    metrics.in_stock = market.in_stock
    metrics.out_of_stock = market.out_of_stock
    metrics.no_stock = market.no_stock
    metrics.average_price = market.average_price
    metrics.categories = dict(market.categories)


def _order(metrics: EcosystemDay, order: OrderSnapshot) -> None:
    bucket = metrics.statuses.setdefault(order.status, [0, Decimal()])
    bucket[0] += 1
    bucket[1] += order.amount
    if order.status == "cancelled":
        return
    metrics.orders += 1
    metrics.units += order.units
    metrics.amount += order.amount
    metrics.new_incoming += 1 if order.status == "sent" else 0
    metrics.in_transit += 1 if order.status == "shipped" else 0
    metrics.recent.append(_recent(order))


def _store_row(metrics: EcosystemDay, account: AccountFacts | None, order: OrderSnapshot) -> None:
    row = metrics.store_rows.setdefault(
        order.store_org_id, _account_row(account, order.store_org_id, order.store_name)
    )
    row["orders"] += 1
    row["revenue"] += float(order.amount)
    row["units"] += int(order.units)
    row["last_order"] = max(row.get("last_order") or "", order.created_at.isoformat())


def _supplier_row(
    metrics: EcosystemDay,
    account: AccountFacts | None,
    order: OrderSnapshot,
    products: Mapping[UUID, int],
) -> None:
    row = metrics.supplier_rows.setdefault(
        order.supplier_org_id,
        _account_row(account, order.supplier_org_id, order.supplier_name),
    )
    row["orders"] += 1
    row["amount"] += float(order.amount)
    row["units"] += int(order.units)
    row["cost"] += float(order.cost)
    row["products"] = int(products.get(order.supplier_org_id, 0))
    row["last_order"] = max(row.get("last_order") or "", order.created_at.isoformat())
    stores = set(row.get("store_ids", []))
    stores.add(str(order.store_org_id))
    row["store_ids"] = sorted(stores)
    if account is not None and account.supplier is not None:
        row["rating"] = float(account.supplier.rating)
        row["verified"] = account.supplier.directory_status.value == "verified"


def _account_row(account: AccountFacts | None, account_id: UUID, fallback: str) -> dict[str, Any]:
    return {
        "id": str(account_id),
        "name": fallback if account is None else account.name,
        "city": "" if account is None else account.city,
        "status": "active" if account is None else account.status.value,
        "plan": None if account is None or account.plan_id is None else str(account.plan_id),
        "orders": 0,
        "revenue": 0.0,
        "amount": 0.0,
        "products": 0,
        "rating": 0.0,
        "units": 0,
        "cost": 0.0,
        "last_order": None,
        "store_ids": [],
        "verified": False,
        "sales": 0,
        "sales_revenue": 0.0,
        "sales_profit": 0.0,
        "refunds": 0,
        "refund_amount": 0.0,
    }


def _recent(order: OrderSnapshot) -> dict[str, Any]:
    return {
        "id": str(order.id),
        "number": order.number,
        "store": order.store_name,
        "supplier": order.supplier_name,
        "amount": float(order.amount),
        "status": order.status,
        "created_at": order.created_at.isoformat(),
    }


def _combine(target: EcosystemDay, source: EcosystemDay) -> None:
    for name in (
        "stores",
        "suppliers",
        "orders",
        "units",
        "new_stores",
        "active_stores",
        "paused_stores",
        "pending_stores",
        "verified_suppliers",
        "products",
        "in_stock",
        "out_of_stock",
        "no_stock",
        "drafts",
        "new_incoming",
        "in_transit",
    ):
        setattr(target, name, getattr(target, name) + getattr(source, name))
    target.amount += source.amount
    target.average_price += source.average_price * source.products
    for key, count in source.categories.items():
        target.categories[key] = target.categories.get(key, 0) + count
    for key, bucket in source.statuses.items():
        current = target.statuses.setdefault(key, [0, Decimal()])
        current[0] += bucket[0]
        current[1] += bucket[1]
    _merge(target.store_rows, source.store_rows, "revenue")
    _merge(target.supplier_rows, source.supplier_rows, "amount")
    target.recent.extend(source.recent)
    for key, value in source.metrics.items():
        if value is None:
            target.metrics.setdefault(key, None)
        elif isinstance(value, (int, float)):
            target.metrics[key] = target.metrics.get(key, 0) + value


def _merge(
    target: dict[UUID, dict[str, Any]],
    source: dict[UUID, dict[str, Any]],
    amount_field: str,
) -> None:
    for key, row in source.items():
        current = target.setdefault(key, {**row, amount_field: 0.0, "orders": 0})
        current["store_ids"] = sorted(
            set(current.get("store_ids", [])) | set(row.get("store_ids", []))
        )
        for name in (
            "orders",
            "units",
            "revenue",
            "amount",
            "products",
            "sales",
            "sales_revenue",
            "sales_profit",
            "refunds",
            "refund_amount",
        ):
            current[name] = current.get(name, 0) + row.get(name, 0)


def _finalize(metrics: EcosystemDay) -> None:
    if metrics.products:
        metrics.average_price = (metrics.average_price / metrics.products).quantize(Decimal("0.01"))
    metrics.store_rows = dict(
        sorted(metrics.store_rows.items(), key=lambda item: -item[1]["revenue"])
    )
    metrics.supplier_rows = dict(
        sorted(metrics.supplier_rows.items(), key=lambda item: -item[1]["amount"])
    )
    metrics.recent.sort(key=lambda row: row["created_at"], reverse=True)
    del metrics.recent[RECENT:]
