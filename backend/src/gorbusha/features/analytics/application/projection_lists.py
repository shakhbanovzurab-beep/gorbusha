"""The ranked lists the daily projection stores (G6.1)."""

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


def products(products: dict[UUID, dict[str, Any]]) -> list[dict[str, Any]]:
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
