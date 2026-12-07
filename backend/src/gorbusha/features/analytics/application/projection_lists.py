"""The ranked lists the daily projection stores (G6.1)."""

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID


def top(partners: dict[UUID, dict[str, Any]]) -> list[dict[str, Any]]:
    """The largest partners, by amount and then name."""
    return sorted(partners.values(), key=lambda row: (-row["amount"], row["name"]))[:50]


def categories(categories: dict[str, Decimal]) -> list[dict[str, Any]]:
    """The category rows, by amount."""
    return [
        {"key": key, "amount": float(value)}
        for key, value in sorted(categories.items(), key=lambda item: (-item[1], item[0]))
    ]


def products(products: Mapping[Any, dict[str, Any]]) -> list[dict[str, Any]]:
    """The ten products sold for the most, by amount."""
    return sorted(products.values(), key=lambda row: (-row["amount"], row["name"]))[:10]


def brand_amounts(
    products: dict[UUID, dict[str, Any]], brands: dict[UUID, str]
) -> dict[str, Decimal]:
    """The sold amount of each product's brand, with a readable fallback."""
    found: dict[str, Decimal] = {}
    for product_id, product in products.items():
        brand = brands.get(product_id) or "Без бренда"
        found[brand] = found.get(brand, Decimal()) + Decimal(str(product["amount"]))
    return found


def average(amount: Decimal, orders: int) -> Decimal:
    """The average order amount, with two decimal places."""
    if orders == 0:
        return Decimal()
    return (amount / orders).quantize(Decimal("0.01"))


def days(start: date, end: date) -> list[date]:
    """Every calendar day of a window, both ends counted."""
    found: list[date] = []
    day = start
    while day <= end:
        found.append(day)
        day += timedelta(days=1)
    return found


def attach_recent(stores: dict[UUID, Any], orders: Sequence[Any]) -> None:
    """Keep each store's five newest orders on the day."""
    for order in orders:
        if order.store_org_id == order.supplier_org_id:
            continue
        stores[order.store_org_id].recent.append(
            {
                "id": str(order.id),
                "number": order.number,
                "supplier": order.supplier_name,
                "amount": float(order.amount),
                "status": order.status,
                "created_at": order.created_at.isoformat(),
            }
        )
    for aggregate in stores.values():
        aggregate.recent.sort(key=lambda row: row["created_at"], reverse=True)
        del aggregate.recent[5:]


def attach_sales(
    stores: dict[UUID, Any],
    lines: Sequence[Any],
    brands: Mapping[str, str],
) -> None:
    """Fold paid sale lines into each store's product and brand rows."""
    for line in lines:
        store = stores.get(line.org_id)
        if store is None:
            continue
        key = line.sku or line.name
        product = store.sales_products.setdefault(
            key,
            {"id": key, "name": line.name, "sku": line.sku or None, "quantity": 0, "amount": 0.0},
        )
        product["quantity"] += int(line.quantity)
        product["amount"] += float(line.revenue)
        brand = brands.get(line.sku) or "Без бренда"
        store.sale_brands[brand] = store.sale_brands.get(brand, Decimal()) + Decimal(
            str(line.revenue)
        )
