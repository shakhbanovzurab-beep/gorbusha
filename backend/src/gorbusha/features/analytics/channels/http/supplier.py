"""The supplier's dashboard (`/v1/analytics/dashboard`, G6.2).

The numbers come only from the projection. The employee, department and direction
dimensions have no source (GB-D10), so the answer omits them and the panel adapts.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.supplier import (
    SupplierDashboard,
    SupplierDashboardReads,
)
from gorbusha.features.analytics.channels.http.access import AnalyticsAccess, require_supplier
from gorbusha.features.analytics.domain.windows import SupplierPeriod


class AnalyticsPointOut(BaseModel):
    """One chart point: a business day and its revenue."""

    day: date
    amount: Decimal


class SupplierCatalogueOut(BaseModel):
    """The catalogue at the latest rebuilt day."""

    products: int
    out_of_stock: int
    fresh_at: datetime | None


class SupplierStatusOut(BaseModel):
    """The count and value of the period's orders in one status."""

    key: str
    count: int
    amount: Decimal


class AnalyticsPartnerOut(BaseModel):
    """A store or supplier the account traded with."""

    id: str
    name: str
    orders: int
    amount: Decimal


class AnalyticsCategoryOut(BaseModel):
    """Revenue or catalogue rows of one category."""

    key: str
    amount: Decimal


class SupplierProductOut(BaseModel):
    """A product sold in the period."""

    id: str
    name: str
    sku: str | None
    quantity: int
    amount: Decimal


class SupplierDashboardOut(BaseModel):
    """The supplier dashboard's contract."""

    period: SupplierPeriod
    points: list[AnalyticsPointOut]
    total: Decimal
    previous: Decimal
    delta: float | None
    average_per_day: Decimal
    average_order: Decimal
    average_order_delta: float | None
    orders: int
    orders_delta: float | None
    buyers: int
    buyers_delta: float | None
    pending_orders: int
    active_products: int
    margin: Decimal
    catalogue: SupplierCatalogueOut
    statuses: list[SupplierStatusOut]
    top_stores: list[AnalyticsPartnerOut]
    top_categories: list[AnalyticsCategoryOut]
    top_products: list[SupplierProductOut]
    top_brands: list[AnalyticsCategoryOut]
    dimensions: None = None


def dashboard_of(facts: SupplierDashboard) -> SupplierDashboardOut:
    """The application's facts as the route's contract."""
    return SupplierDashboardOut(
        period=facts.period,
        points=[AnalyticsPointOut(day=point.day, amount=point.amount) for point in facts.points],
        total=facts.total,
        previous=facts.previous,
        delta=facts.delta,
        average_per_day=facts.average_per_day,
        average_order=facts.average_order,
        average_order_delta=facts.average_order_delta,
        orders=facts.orders,
        orders_delta=facts.orders_delta,
        buyers=facts.buyers,
        buyers_delta=facts.buyers_delta,
        pending_orders=facts.pending_orders,
        active_products=facts.active_products,
        margin=facts.margin,
        catalogue=SupplierCatalogueOut(
            products=facts.catalogue.products,
            out_of_stock=facts.catalogue.out_of_stock,
            fresh_at=facts.catalogue.fresh_at,
        ),
        statuses=[
            SupplierStatusOut(key=row.key, count=row.count, amount=row.amount)
            for row in facts.statuses
        ],
        top_stores=[AnalyticsPartnerOut(**_partner(row)) for row in facts.top_stores],
        top_categories=[AnalyticsCategoryOut(**_category(row)) for row in facts.top_categories],
        top_products=[SupplierProductOut(**_product(row)) for row in facts.top_products],
        top_brands=[AnalyticsCategoryOut(**_category(row)) for row in facts.top_brands],
    )


def build_supplier_router(
    reads: SupplierDashboardReads, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The supplier's period dashboard, from its own projected days."""
    router = APIRouter(prefix="/v1/analytics", tags=["analytics"])
    dependency = require_supplier(transactions, ports)

    @router.get("/dashboard")
    async def supplier_dashboard(
        access: Annotated[AnalyticsAccess, Depends(dependency)],
        period: SupplierPeriod = SupplierPeriod.MONTH,
        employees: Annotated[list[str] | None, Query()] = None,
        departments: Annotated[list[str] | None, Query()] = None,
        directions: Annotated[list[str] | None, Query()] = None,
    ) -> SupplierDashboardOut:
        """Revenue, orders, margin and the catalogue of the period."""
        del employees, departments, directions
        return dashboard_of(await reads.read(access.home, access.account_id, period))

    return router


def _partner(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "name": str(row.get("name", "")),
        "orders": int(row.get("orders", 0)),
        "amount": Decimal(str(row.get("amount", 0))),
    }


def _category(row: dict[str, Any]) -> dict[str, Any]:
    return {"key": str(row["key"]), "amount": Decimal(str(row.get("amount", 0)))}


def _product(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "name": str(row.get("name", "")),
        "sku": None if row.get("sku") is None else str(row["sku"]),
        "quantity": int(row.get("quantity", 0)),
        "amount": Decimal(str(row.get("amount", 0))),
    }
