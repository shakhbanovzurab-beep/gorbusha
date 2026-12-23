"""What the model must know to write an analytics query without reading the handbook first.

The card travels in the description of `analytics.query`'s `sql` argument: it is always there
when the tool is, a provider caches it with the tools, and it costs a round to nobody. It holds
the tables with their columns for both sides of the market and the rules a number is wrong
without; the handbook keeps the rest. A test holds every table and column named here against
the ones each side's statements can read.
"""

from typing import Final

from gorbusha.features.workspaces.contracts import AccountKind

type Columns = dict[str, str]

# Таблица → столбцы, как их видит запрос; пояснение значения — в скобках после имени.
COMMON: Final[Columns] = {
    "orders": (
        "id, number, org_id (the store), supplier_org_id, store_name, store_city, supplier_name, "
        "status (sent, processing, packed, shipped, delivered, cancelled), payment (pending, "
        "paid), delivery, comment, expected_at, created_at"
    ),
    "order_items": "order_id, product_id, name, sku, quantity, price (per unit)",
    "order_events": "order_id, from_status, to_status, actor_side, note, created_at",
    "analytics_account_daily": (
        "day, orders, sales, revenue, purchases, margin (per business day, by the rules below; "
        "a day may be missing)"
    ),
}
STORE: Final[Columns] = {
    "sales": (
        "id, number, channel (telegram, site, retail, api), status (paid, pending, refunded), "
        "customer, manager, total, cost, margin, occurred_at"
    ),
    "sale_items": "sale_id, sku, name, quantity, price, cost (both per unit)",
    "store_products": (
        "product_id, sku, name, category ('' is uncategorized), memory, color, country, "
        "supplier_name, purchase_price, retail_price (null: the store's markup applies), manual, "
        "hidden_at (null: visible)"
    ),
    "store_markups": "kind (percent, fixed), value",
    "market_catalog": (
        "catalog_product_id, sku, name, brand, category, storage, color, sale_price (what the "
        "store would pay), stock (null: unknown), supplier_id, supplier_name, supplier_city, "
        "supplier_phone, min_order (every supplier's current offers)"
    ),
}
SUPPLIER: Final[Columns] = {
    "order_items": "cost (besides the columns above: its own purchase cost per unit)",
    "market_listings": (
        "product_id, sku, name, brand, category, purchase_price, sale_price, stock (null: "
        "unknown), reserved_stock, updated_at (its current assortment)"
    ),
    "product_offers": "product_id, vendor_id, price, sale_price, stock",
    "vendors": "id, name",
}
RULES: Final = (
    "- Rows are this account's only: never filter by an account id.",
    "- A business day is in Moscow: today is (now() AT TIME ZONE 'Europe/Moscow')::date, a "
    "row's day is (created_at AT TIME ZONE 'Europe/Moscow')::date. The last 30 days are day > "
    "today - 30 AND day <= today; compare them with the 30 days before. A question without a "
    "period, or about now, is about them: an all-time figure only when asked, and called that.",
    "- A chart or table by day shows every day: start from generate_series(0, 29) AS d, day = "
    "today - d, LEFT JOIN the figures and coalesce to 0.",
    "- A store's revenue is sum(total) and its margin sum(margin) of sales with status 'paid'; "
    "pending is not revenue, refunded is reported apart. Its purchases are price * quantity of "
    "orders that are not cancelled. A supplier's revenue is price * quantity and its margin "
    "(price - cost) * quantity of orders that are not cancelled. A sale at a loss is a line with "
    "price < cost: a good's total hides it.",
    "- Joined to its lines an order or a sale repeats: count(DISTINCT o.id), and never sum its own "
    "total there. A top list has the whole total in its own column: sum(sum(x)) OVER ().",
    "- Join goods by lower(trim(sku)), round money to 2 decimals and percentages to 1, divide by "
    "nullif.",
    "- A store's stock on hand, computed retail prices, what runs out and what does not sell are "
    "not here: read inventory__products.",
    "- Compute every total, difference, share and percentage of the answer in the query, and "
    "related questions in one: CTEs, FILTER, GROUPING SETS, UNION ALL.",
)
INTRO: Final = (
    "One PostgreSQL SELECT or WITH over these tables, named without a schema: no comments, "
    "semicolons, quoted names or writes; at most 200 rows come back."
)


def _tables(title: str, tables: Columns) -> str:
    listed = "\n".join(f"{name}: {columns}" for name, columns in tables.items())
    return f"{title}\n{listed}"


CARD: Final = "\n".join(
    (
        INTRO,
        _tables("Both sides:", COMMON),
        _tables("Only a store:", STORE),
        _tables("Only a supplier:", SUPPLIER),
        "Rules:",
        *RULES,
    )
)
TABLES_NAMED: Final[dict[AccountKind, tuple[Columns, ...]]] = {
    AccountKind.STORE: (COMMON, STORE),
    AccountKind.SUPPLIER: (COMMON, SUPPLIER),
}


__all__ = ["CARD", "TABLES_NAMED"]
