"""The operator dashboard's response contract (G6.4, ADR 0091)."""

from decimal import Decimal
from typing import Any

from gorbusha.features.analytics.application.ecosystem import EcosystemDashboard
from gorbusha.features.analytics.channels.http.ecosystem_schemas import (
    EcosystemAttentionOut,
    EcosystemCatalogOut,
    EcosystemDashboardOut,
    EcosystemFinanceOut,
    EcosystemLeoOut,
    EcosystemOrdersOut,
    EcosystemPointOut,
    EcosystemPreviousOut,
    EcosystemRecentOut,
    EcosystemStatusOut,
    EcosystemStorageOut,
    EcosystemStoreRowOut,
    EcosystemStoresOut,
    EcosystemSupplierRowOut,
    EcosystemSuppliersOut,
    EcosystemTopStoreOut,
    EcosystemTopSupplierOut,
)
from gorbusha.features.analytics.channels.http.store import StoreCategoryOut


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
        finance=EcosystemFinanceOut(**facts.finance),
        previous=EcosystemPreviousOut(**facts.previous),
        leo=EcosystemLeoOut(**facts.leo),
        storage=EcosystemStorageOut(**facts.storage),
        supplier_rows=[EcosystemSupplierRowOut(**row) for row in facts.supplier_rows],
        store_rows=[EcosystemStoreRowOut(**row) for row in facts.store_rows],
        series=[EcosystemPointOut(**row) for row in facts.series],
    )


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
        products=int(row.get("products", 0)),
        orders=int(row.get("orders", 0)),
        amount=Decimal(str(row.get("amount", 0))),
    )
