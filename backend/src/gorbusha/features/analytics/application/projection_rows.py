"""The daily rows a rebuild writes: per account, the order funnel and catalogue health (G6.1)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from gorbusha.features.analytics.application.projection_lists import (
    average as _average,
)
from gorbusha.features.analytics.application.projection_lists import (
    categories as _categories,
)
from gorbusha.features.analytics.application.projection_lists import (
    products as _products,
)
from gorbusha.features.analytics.application.projection_lists import (
    top as _top,
)
from gorbusha.features.analytics.infrastructure.records import (
    AccountDaily,
    CatalogHealth,
    OrderFunnel,
)
from gorbusha.features.catalog.contracts.analytics import MarketSnapshot, SupplierCatalogSnapshot
from gorbusha.features.sales.contracts.analytics import StoreSalesTotals
from gorbusha.features.workspaces.contracts import AccountFacts, AccountKind

STATUS_ORDER = ("sent", "processing", "packed", "shipped", "delivered", "cancelled")


@dataclass(slots=True)
class DayAggregate:
    """One supplier's or store's numbers for the day."""

    orders: int = 0
    amount: Decimal = Decimal()
    cost: Decimal = Decimal()
    statuses: dict[str, dict[str, Any]] = field(default_factory=dict)
    partners: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    products: dict[UUID, dict[str, Any]] = field(default_factory=dict)
    categories: dict[str, Decimal] = field(default_factory=dict)
    brands: dict[str, Decimal] = field(default_factory=dict)
    sales_products: dict[str, dict[str, Any]] = field(default_factory=dict)
    sale_brands: dict[str, Decimal] = field(default_factory=dict)
    positions: int = 0
    recent: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class DayContext:
    """What the source ports returned for one business day."""

    day: date
    accounts: Mapping[UUID, AccountFacts]
    catalogs: Mapping[UUID, SupplierCatalogSnapshot]
    current: Mapping[UUID, Mapping[str, int]]
    drafts: Mapping[UUID, int]
    sales: Mapping[UUID, StoreSalesTotals]
    market: MarketSnapshot
    now: datetime


def account_rows(
    stores: dict[UUID, DayAggregate],
    suppliers: dict[UUID, DayAggregate],
    context: DayContext,
) -> list[AccountDaily]:
    rows: list[AccountDaily] = []
    for account, aggregate in stores.items():
        if (
            account not in context.accounts
            or context.accounts[account].kind is not AccountKind.STORE
        ):
            continue
        totals = context.sales.get(account)
        revenue = Decimal() if totals is None else totals.revenue
        margin = Decimal() if totals is None else totals.margin
        rows.append(
            AccountDaily(
                account_id=account,
                day=context.day,
                orders=aggregate.orders,
                draft_orders=context.drafts.get(account, 0),
                sales=0 if totals is None else totals.count,
                pending_positions=aggregate.positions,
                revenue=revenue,
                purchases=aggregate.amount,
                average_order=_average(aggregate.amount, aggregate.orders),
                margin=margin,
                catalog_products=context.market.products,
                out_of_stock=context.market.out_of_stock,
                fresh_at=None,
                status_counts=dict(context.current.get(account, {})),
                top_stores=[],
                top_categories=[],
                top_products=_products(aggregate.sales_products),
                top_brands=_categories(aggregate.sale_brands),
                top_suppliers=_top(aggregate.partners),
                recent_orders=aggregate.recent,
                catalog_categories=[
                    {"key": key, "count": value} for key, value in context.market.categories
                ],
                updated_at=context.now,
            )
        )
    for account, aggregate in suppliers.items():
        if (
            account not in context.accounts
            or context.accounts[account].kind is not AccountKind.SUPPLIER
        ):
            continue
        catalog = context.catalogs.get(account)
        margin = aggregate.amount - aggregate.cost
        rows.append(
            AccountDaily(
                account_id=account,
                day=context.day,
                orders=aggregate.orders,
                draft_orders=0,
                sales=0,
                pending_positions=0,
                revenue=aggregate.amount,
                purchases=Decimal(),
                average_order=_average(aggregate.amount, aggregate.orders),
                margin=max(margin, Decimal()),
                catalog_products=0 if catalog is None else catalog.products,
                out_of_stock=0 if catalog is None else catalog.out_of_stock,
                fresh_at=None if catalog is None else catalog.last_import_at,
                status_counts=dict(context.current.get(account, {})),
                top_stores=_top(aggregate.partners),
                top_categories=_categories(aggregate.categories),
                top_products=_products(aggregate.products),
                top_brands=_categories(aggregate.brands),
                top_suppliers=[],
                recent_orders=[],
                catalog_categories=[],
                updated_at=context.now,
            )
        )
    return rows


def funnel_rows(
    day: date,
    stores: dict[UUID, DayAggregate],
    suppliers: dict[UUID, DayAggregate],
    accounts: dict[UUID, AccountFacts],
) -> list[OrderFunnel]:
    rows: list[OrderFunnel] = []
    for account, aggregate in {**stores, **suppliers}.items():
        if account not in accounts:
            continue
        for status in STATUS_ORDER:
            bucket = aggregate.statuses.get(status)
            if bucket is None:
                continue
            rows.append(
                OrderFunnel(
                    account_id=account,
                    day=day,
                    status=status,
                    count=bucket["count"],
                    amount=bucket["amount"],
                )
            )
    return rows


def health_rows(
    day: date,
    suppliers: dict[UUID, DayAggregate],
    catalogs: Mapping[UUID, SupplierCatalogSnapshot],
) -> list[CatalogHealth]:
    return [
        CatalogHealth(
            account_id=account,
            day=day,
            products=0 if catalog is None else catalog.products,
            in_stock=0 if catalog is None else catalog.in_stock,
            out_of_stock=0 if catalog is None else catalog.out_of_stock,
            no_stock=0 if catalog is None else catalog.no_stock,
            last_import_at=None if catalog is None else catalog.last_import_at,
        )
        for account, catalog in ((account, catalogs.get(account)) for account in suppliers)
    ]
