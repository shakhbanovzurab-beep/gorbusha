"""Aggregation of the ecosystem projection's daily metrics (ADR 0091)."""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from gorbusha.features.analytics.infrastructure.records import EcosystemDaily
from gorbusha.features.files.domain.quota import DEFAULT_FILE_MANAGER_GB, GIB


def _metric(rows: Sequence[EcosystemDaily], key: str) -> float:
    return sum(float(row.metrics.get(key, 0) or 0) for row in rows)


def _latest_metric(rows: Sequence[EcosystemDaily], key: str) -> int:
    for row in reversed(rows):
        if key in row.metrics:
            return int(row.metrics.get(key, 0) or 0)
    return 0


def finance_of(rows: Sequence[EcosystemDaily]) -> dict[str, Any]:
    orders = sum(row.orders for row in rows)
    gmv = sum((row.amount for row in rows), Decimal())
    revenue = Decimal(str(_metric(rows, "sales_revenue")))
    profit = Decimal(str(_metric(rows, "sales_profit")))
    sales = int(_metric(rows, "sales"))
    cancelled, cancelled_amount = _cancelled(rows)
    active_stores, active_suppliers = _active(rows)
    total_orders = orders + cancelled
    return {
        "gmv": gmv,
        "orders": orders,
        "units": sum(row.units for row in rows),
        "average_order": gmv / orders if orders else Decimal(),
        "revenue": revenue,
        "profit": profit,
        "margin": revenue - profit,
        "margin_percent": float(profit / revenue * 100) if revenue else None,
        "sales": sales,
        "average_sale": revenue / sales if sales else Decimal(),
        "refunds": int(_metric(rows, "refunds")),
        "refund_amount": Decimal(str(_metric(rows, "refund_amount"))),
        "cancelled": cancelled,
        "cancelled_amount": cancelled_amount,
        "cancelled_share": cancelled / total_orders * 100 if total_orders else None,
        "active_stores": active_stores,
        "active_suppliers": active_suppliers,
        "users_total": _latest_metric(rows, "users_total"),
        "users_new": int(_metric(rows, "users_new")),
        "users_active": max(
            (int(row.metrics.get("users_active", 0) or 0) for row in rows), default=0
        ),
    }


def _cancelled(rows: Sequence[EcosystemDaily]) -> tuple[int, Decimal]:
    count = 0
    amount = Decimal()
    for row in rows:
        for item in row.status_rows:
            if item.get("key") == "cancelled":
                count += int(item.get("count", 0))
                amount += Decimal(str(item.get("amount", 0)))
    return count, amount


def _active(rows: Sequence[EcosystemDaily]) -> tuple[int, int]:
    stores: set[str] = set()
    suppliers: set[str] = set()
    for row in rows:
        for item in row.store_rows:
            if int(item.get("orders", 0)) > 0 or int(item.get("sales", 0)) > 0:
                stores.add(str(item["id"]))
        for item in row.supplier_rows:
            if int(item.get("orders", 0)) > 0:
                suppliers.add(str(item["id"]))
    return len(stores), len(suppliers)


def previous_of(rows: Sequence[EcosystemDaily]) -> dict[str, Any]:
    return {
        "gmv": sum((row.amount for row in rows), Decimal()),
        "orders": sum(row.orders for row in rows),
        "revenue": Decimal(str(_metric(rows, "sales_revenue"))),
        "sales": int(_metric(rows, "sales")),
    }


def leo_of(rows: Sequence[EcosystemDaily]) -> dict[str, Any]:
    rub = [
        float(row.metrics["leo_cost_rub"])
        for row in rows
        if row.metrics.get("leo_cost_rub") is not None
    ]
    return {
        "requests": int(_metric(rows, "leo_requests")),
        "failed": int(_metric(rows, "leo_failed")),
        "active_users": max(
            (int(row.metrics.get("leo_active_users", 0) or 0) for row in rows), default=0
        ),
        "cost_usd": Decimal(str(_metric(rows, "leo_cost_usd"))),
        "cost_rub": None if not rub else Decimal(str(sum(rub))),
        "input_tokens": int(_metric(rows, "leo_input_tokens")),
        "output_tokens": int(_metric(rows, "leo_output_tokens")),
        "cached_tokens": int(_metric(rows, "leo_cached_tokens")),
        "audio_tokens": int(_metric(rows, "leo_audio_tokens")),
        "image_tokens": int(_metric(rows, "leo_image_tokens")),
    }


def storage_of(latest: EcosystemDaily | None) -> dict[str, Any]:
    metrics = {} if latest is None else latest.metrics
    return {
        "used_bytes": int(metrics.get("storage_used", 0) or 0),
        "files": int(metrics.get("storage_files", 0) or 0),
        "limit_bytes": DEFAULT_FILE_MANAGER_GB * GIB,
        "over_80": int(metrics.get("storage_over_80", 0) or 0),
        "over_90": int(metrics.get("storage_over_90", 0) or 0),
        "over_100": int(metrics.get("storage_over_100", 0) or 0),
    }


def supplier_rows_of(rows: Sequence[EcosystemDaily]) -> tuple[dict[str, Any], ...]:
    found: dict[str, dict[str, Any]] = {}
    for row in rows:
        for item in row.supplier_rows:
            current = found.setdefault(
                str(item["id"]), {**item, "orders": 0, "units": 0, "gmv": 0.0, "cost": 0.0}
            )
            current["orders"] += int(item.get("orders", 0))
            current["units"] += int(item.get("units", 0))
            current["gmv"] += float(item.get("amount", 0))
            current["cost"] += float(item.get("cost", 0))
            current["store_ids"] = sorted(
                set(current.get("store_ids", [])) | set(item.get("store_ids", []))
            )
            current["last_order"] = max(
                current.get("last_order") or "", item.get("last_order") or ""
            )
            current["products"] = max(current.get("products", 0), int(item.get("products", 0)))
            current["verified"] = bool(item.get("verified", False))
    result = []
    for item in found.values():
        gmv = Decimal(str(item["gmv"]))
        margin = gmv - Decimal(str(item["cost"]))
        result.append(
            {
                "id": str(item["id"]),
                "name": str(item.get("name", "")),
                "city": str(item.get("city", "")),
                "status": str(item.get("status", "")),
                "verified": item["verified"],
                "rating": float(item.get("rating", 0)),
                "orders": item["orders"],
                "units": item["units"],
                "gmv": gmv,
                "margin": margin,
                "margin_percent": float(margin / gmv * 100) if gmv else None,
                "stores": len(item["store_ids"]),
                "cancelled": 0,
                "cancelled_amount": Decimal(),
                "products": item["products"],
                "in_stock": 0,
                "last_order": item["last_order"] or None,
                "last_import": None,
            }
        )
    return tuple(sorted(result, key=lambda row: -row["gmv"]))


def store_rows_of(rows: Sequence[EcosystemDaily]) -> tuple[dict[str, Any], ...]:
    found: dict[str, dict[str, Any]] = {}
    for row in rows:
        for item in row.store_rows:
            current = found.setdefault(
                str(item["id"]),
                {
                    **item,
                    "orders": 0,
                    "units": 0,
                    "purchases": 0.0,
                    "sales": 0,
                    "revenue": 0.0,
                    "profit": 0.0,
                },
            )
            current["orders"] += int(item.get("orders", 0))
            current["units"] += int(item.get("units", 0))
            current["purchases"] += float(item.get("revenue", 0))
            current["sales"] += int(item.get("sales", 0))
            current["revenue"] += float(item.get("sales_revenue", 0))
            current["profit"] += float(item.get("sales_profit", 0))
            current["last_order"] = max(
                current.get("last_order") or "", item.get("last_order") or ""
            )
    result = []
    for item in found.values():
        purchases = Decimal(str(item["purchases"]))
        revenue = Decimal(str(item["revenue"]))
        profit = Decimal(str(item["profit"]))
        orders = item["orders"]
        sales = item["sales"]
        result.append(
            {
                "id": str(item["id"]),
                "name": str(item.get("name", "")),
                "city": str(item.get("city", "")),
                "status": str(item.get("status", "")),
                "orders": orders,
                "purchases": purchases,
                "units": item["units"],
                "average_order": purchases / orders if orders else Decimal(),
                "revenue": revenue,
                "profit": profit,
                "margin": revenue - profit,
                "margin_percent": float(profit / revenue * 100) if revenue else None,
                "sales": sales,
                "average_sale": revenue / sales if sales else Decimal(),
                "refunds": 0,
                "refund_amount": Decimal(),
                "active_products": 0,
                "last_order": item["last_order"] or None,
                "last_sale": None,
            }
        )
    return tuple(sorted(result, key=lambda row: (-row["revenue"], -row["purchases"])))
