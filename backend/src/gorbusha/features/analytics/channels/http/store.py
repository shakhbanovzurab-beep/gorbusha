"""The store's dashboard (`/v1/analytics/store`, G6.3)."""

from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.store import StoreDashboard, StoreDashboardReads
from gorbusha.features.analytics.channels.http.access import AnalyticsAccess, require_store
from gorbusha.features.analytics.channels.http.supplier import (
    AnalyticsCategoryOut,
    AnalyticsPartnerOut,
    AnalyticsPointOut,
)
from gorbusha.features.analytics.domain.windows import StorePeriod


class StoreDashboardProductOut(BaseModel):
    """One product of the store's paid sales."""

    key: str
    name: str
    sku: str | None
    quantity: int
    amount: Decimal


class StoreCategoryOut(BaseModel):
    """One catalogue category and how many products it holds."""

    key: str
    count: int


class StoreRecentOrderOut(BaseModel):
    """The newest purchase order the panel shows."""

    id: str
    number: str
    supplier: str
    amount: Decimal
    status: str
    created_at: str


class StoreAttentionOut(BaseModel):
    """What needs the shop's hand today."""

    drafts: int
    shipped: int
    out_of_stock: int


class StoreDashboardOut(BaseModel):
    """The store dashboard's contract."""

    period: StorePeriod
    points: list[AnalyticsPointOut]
    revenue_points: list[AnalyticsPointOut]
    profit_points: list[AnalyticsPointOut]
    total: Decimal
    previous: Decimal
    delta: float | None
    revenue: Decimal
    revenue_delta: float | None
    profit: Decimal
    profit_delta: float | None
    sales: int
    sales_delta: float | None
    purchased_units: int
    active_products: int
    pending_positions: int
    active_orders: int
    shipped_orders: int
    draft_orders: int
    suppliers: int
    average_order: Decimal
    out_of_stock: int
    top_suppliers: list[AnalyticsPartnerOut]
    top_products: list[StoreDashboardProductOut]
    top_brands: list[AnalyticsCategoryOut]
    categories: list[StoreCategoryOut]
    recent: list[StoreRecentOrderOut]
    attention: StoreAttentionOut


def dashboard_of(facts: StoreDashboard) -> StoreDashboardOut:
    """The application's facts as the route's contract."""
    return StoreDashboardOut(
        period=facts.period,
        points=[AnalyticsPointOut(day=point.day, amount=point.amount) for point in facts.points],
        revenue_points=[
            AnalyticsPointOut(day=point.day, amount=point.amount) for point in facts.revenue_points
        ],
        profit_points=[
            AnalyticsPointOut(day=point.day, amount=point.amount) for point in facts.profit_points
        ],
        total=facts.total,
        previous=facts.previous,
        delta=facts.delta,
        revenue=facts.revenue,
        revenue_delta=facts.revenue_delta,
        profit=facts.profit,
        profit_delta=facts.profit_delta,
        sales=facts.sales,
        sales_delta=facts.sales_delta,
        purchased_units=facts.purchased_units,
        active_products=facts.active_products,
        pending_positions=facts.pending_positions,
        active_orders=facts.active_orders,
        shipped_orders=facts.shipped_orders,
        draft_orders=facts.draft_orders,
        suppliers=facts.suppliers,
        average_order=facts.average_order,
        out_of_stock=facts.out_of_stock,
        top_suppliers=[AnalyticsPartnerOut(**_partner(row)) for row in facts.top_suppliers],
        top_products=[_product(row) for row in facts.top_products],
        top_brands=[
            AnalyticsCategoryOut(key=str(row["key"]), amount=Decimal(str(row["amount"])))
            for row in facts.top_brands
        ],
        categories=[_category(row) for row in facts.categories],
        recent=[_recent(row) for row in facts.recent],
        attention=StoreAttentionOut(
            drafts=facts.attention.drafts,
            shipped=facts.attention.shipped,
            out_of_stock=facts.attention.out_of_stock,
        ),
    )


def build_store_router(
    reads: StoreDashboardReads, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The store's period dashboard, from its own projected days."""
    router = APIRouter(prefix="/v1/analytics", tags=["analytics"])
    dependency = require_store(transactions, ports)

    @router.get("/store")
    async def store_dashboard(
        access: Annotated[AnalyticsAccess, Depends(dependency)],
        period: StorePeriod = StorePeriod.QUARTER,
    ) -> StoreDashboardOut:
        """Spend, supplier orders, the catalogue and what needs attention."""
        return dashboard_of(await reads.read(access.home, access.account_id, period))

    return router


def _partner(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "name": str(row.get("name", "")),
        "orders": int(row.get("orders", 0)),
        "amount": Decimal(str(row.get("amount", 0))),
    }


def _category(row: dict[str, Any]) -> StoreCategoryOut:
    return StoreCategoryOut(key=str(row["key"]), count=int(row.get("count", 0)))


def _recent(row: dict[str, Any]) -> StoreRecentOrderOut:
    return StoreRecentOrderOut(
        id=str(row["id"]),
        number=str(row.get("number", "")),
        supplier=str(row.get("supplier", "")),
        amount=Decimal(str(row.get("amount", 0))),
        status=str(row.get("status", "")),
        created_at=str(row.get("created_at", "")),
    )


def _product(row: dict[str, Any]) -> StoreDashboardProductOut:
    return StoreDashboardProductOut(
        key=str(row.get("id", row.get("name", ""))),
        name=str(row.get("name", "")),
        sku=None if row.get("sku") is None else str(row["sku"]),
        quantity=int(row.get("quantity", 0)),
        amount=Decimal(str(row.get("amount", 0))),
    )
