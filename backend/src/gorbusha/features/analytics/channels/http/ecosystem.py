"""The operator's ecosystem dashboard (`/v1/analytics/ecosystem`, G6.4)."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.ecosystem import (
    EcosystemDashboard,
    EcosystemDashboardReads,
)
from gorbusha.features.analytics.channels.http.store import StoreCategoryOut
from gorbusha.features.analytics.domain.windows import EcosystemPeriod
from gorbusha.features.identity.contracts import require_admin


class EcosystemStoresOut(BaseModel):
    """The store base and how many joined in the period."""

    total: int
    active: int
    paused: int
    pending: int
    new_in_period: int


class EcosystemSuppliersOut(BaseModel):
    """The supplier base and how many are verified."""

    total: int
    verified: int


class EcosystemStatusOut(BaseModel):
    """One status of the single order funnel."""

    key: str
    count: int
    amount: Decimal


class EcosystemRecentOut(BaseModel):
    """One of the newest orders, with both sides' names."""

    id: str
    number: str
    store: str
    supplier: str
    amount: Decimal
    status: str
    created_at: str


class EcosystemOrdersOut(BaseModel):
    """The one order funnel: both panels used to count the same orders twice."""

    count: int
    units: int
    amount: Decimal
    statuses: list[EcosystemStatusOut]
    recent: list[EcosystemRecentOut]


class EcosystemCatalogOut(BaseModel):
    """The live catalogue of both homes."""

    products: int
    in_stock: int
    out_of_stock: int
    no_stock: int
    suppliers: int
    average_price: Decimal
    categories: list[StoreCategoryOut]


class EcosystemTopStoreOut(BaseModel):
    """A store by purchases in the period."""

    id: str
    name: str
    city: str
    plan: str | None
    status: str
    orders: int
    revenue: Decimal


class EcosystemTopSupplierOut(BaseModel):
    """A supplier by orders received in the period."""

    id: str
    name: str
    city: str
    rating: float
    delivery_days: int
    products: int
    orders: int
    amount: Decimal


class EcosystemAttentionOut(BaseModel):
    """What the operator should look at now."""

    new_incoming: int
    drafts: int
    in_transit: int
    out_of_stock: int
    paused_stores: int


class EcosystemDashboardOut(BaseModel):
    """The operator dashboard's contract."""

    period: EcosystemPeriod
    since: date | None
    stores: EcosystemStoresOut
    suppliers: EcosystemSuppliersOut
    orders: EcosystemOrdersOut
    catalog: EcosystemCatalogOut
    top_stores: list[EcosystemTopStoreOut]
    top_suppliers: list[EcosystemTopSupplierOut]
    attention: EcosystemAttentionOut
    recent: list[EcosystemRecentOut]


def dashboard_of(facts: EcosystemDashboard) -> EcosystemDashboardOut:
    """The application's facts as the route's contract."""
    orders = facts.orders
    return EcosystemDashboardOut(
        period=facts.period,
        since=facts.since,
        stores=EcosystemStoresOut(**facts.stores),
        suppliers=EcosystemSuppliersOut(**facts.suppliers),
        orders=EcosystemOrdersOut(
            count=int(orders["count"]),
            units=int(orders["units"]),
            amount=Decimal(str(orders["amount"])),
            statuses=[_status(row) for row in orders["statuses"]],
            recent=[_flow(row) for row in orders["recent"]],
        ),
        catalog=EcosystemCatalogOut(
            products=int(facts.catalog["products"]),
            in_stock=int(facts.catalog["in_stock"]),
            out_of_stock=int(facts.catalog["out_of_stock"]),
            no_stock=int(facts.catalog["no_stock"]),
            suppliers=int(facts.catalog["suppliers"]),
            average_price=Decimal(str(facts.catalog["average_price"])),
            categories=[
                StoreCategoryOut(key=str(row["key"]), count=int(row["count"]))
                for row in facts.catalog["categories"]
            ],
        ),
        top_stores=[_top_store(row) for row in facts.top_stores],
        top_suppliers=[_top_supplier(row) for row in facts.top_suppliers],
        attention=EcosystemAttentionOut(**facts.attention),
        recent=[_flow(row) for row in facts.recent],
    )


def build_ecosystem_router(reads: EcosystemDashboardReads, ports: PortDirectory) -> APIRouter:
    """The operator's dashboard; only the admin's live session reads it."""
    router = APIRouter(prefix="/v1/analytics", tags=["analytics"])
    dependency = require_admin(ports)

    @router.get("/ecosystem")
    async def ecosystem_dashboard(
        _admin: Annotated[None, Depends(dependency)],
        period: EcosystemPeriod = EcosystemPeriod.MONTH,
    ) -> EcosystemDashboardOut:
        """Both bases, one order funnel, the catalogue and what needs attention."""
        return dashboard_of(await reads.read(period))

    return router


def _status(row: dict[str, Any]) -> EcosystemStatusOut:
    return EcosystemStatusOut(
        key=str(row["key"]), count=int(row.get("count", 0)),
        amount=Decimal(str(row.get("amount", 0))),
    )  # fmt: skip


def _flow(row: dict[str, Any]) -> EcosystemRecentOut:
    return EcosystemRecentOut(
        id=str(row["id"]),
        number=str(row.get("number", "")),
        store=str(row.get("store", "")),
        supplier=str(row.get("supplier", "")),
        amount=Decimal(str(row.get("amount", 0))),
        status=str(row.get("status", "")),
        created_at=str(row.get("created_at", "")),
    )


def _top_store(row: dict[str, Any]) -> EcosystemTopStoreOut:
    return EcosystemTopStoreOut(
        id=str(row["id"]),
        name=str(row.get("name", "")),
        city=str(row.get("city", "")),
        plan=None if row.get("plan") is None else str(row["plan"]),
        status=str(row.get("status", "")),
        orders=int(row.get("orders", 0)),
        revenue=Decimal(str(row.get("revenue", 0))),
    )


def _top_supplier(row: dict[str, Any]) -> EcosystemTopSupplierOut:
    return EcosystemTopSupplierOut(
        id=str(row["id"]),
        name=str(row.get("name", "")),
        city=str(row.get("city", "")),
        rating=float(row.get("rating", 0)),
        delivery_days=int(row.get("delivery_days", 0)),
        products=int(row.get("products", 0)),
        orders=int(row.get("orders", 0)),
        amount=Decimal(str(row.get("amount", 0))),
    )
