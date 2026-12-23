"""The analytics tables and handbook parts of each side of the market.

A store reads its own assortment, the public supplier market views, its orders and sales;
a supplier reads its catalogue, listings, price lists, orders and projections. The SQL
runner refuses every table of the other side, so a model cannot waste rounds on tables
that row-level security would return empty.

An order's rows belong to both of its sides, its columns do not: the supplier's purchase cost
of a line, when the other side put the order out of its list and the keys of an API call stay
with their owner, so each side's statements read only the columns named here.
"""

from importlib.resources import files  # nosemgrep — ниже Python 3.7 код не работает
from typing import Final, Literal

from gorbusha.features.workspaces.contracts import AccountKind

GuideTopic = Literal["schema", "metrics", "examples"]

COMMON_TABLES: Final = frozenset(
    {
        "orders",
        "order_items",
        "order_events",
        "order_drafts",
        "order_draft_items",
        "sales",
        "sale_items",
        "analytics_account_daily",
        "analytics_order_funnel",
    }
)
STORE_OWN_TABLES: Final = COMMON_TABLES | frozenset(
    {
        "store_products",
        "store_markups",
        "market_catalog",
        "market_offers",
    }
)
# Представления market_catalog и market_offers раскрываются в плане в свои базовые таблицы;
# проверка плана должна их видеть. RLS магазина оставляет от них нули.
STORE_TABLES: Final = STORE_OWN_TABLES | frozenset(
    {
        "market_listings",
        "catalog_products",
        "product_offers",
        "organizations",
        "supplier_profiles",
    }
)
SUPPLIER_TABLES: Final = COMMON_TABLES | frozenset(
    {
        "catalog_products",
        "product_offers",
        "vendors",
        "price_lists",
        "market_listings",
        "products",
        "analytics_catalog_health",
    }
)
ORDER_COLUMNS: Final = (
    "id", "number", "draft_id", "org_id", "supplier_org_id", "store_name", "store_city",
    "store_contact", "store_phone", "supplier_name", "supplier_city", "supplier_contact",
    "supplier_phone", "status", "payment", "delivery", "comment", "expected_at", "created_at",
    "updated_at",
)  # fmt: skip
ORDER_LINE_COLUMNS: Final = (
    "id", "order_id", "org_id", "supplier_org_id", "product_id", "name", "sku", "quantity",
    "price", "currency", "created_at",
)  # fmt: skip
VISIBLE_COLUMNS: Final[dict[AccountKind, dict[str, tuple[str, ...]]]] = {
    AccountKind.STORE: {"orders": ORDER_COLUMNS, "order_items": ORDER_LINE_COLUMNS},
    AccountKind.SUPPLIER: {
        "orders": ORDER_COLUMNS,
        "order_items": (*ORDER_LINE_COLUMNS, "cost"),
    },
}
ANALYTICS_TABLES: Final = STORE_TABLES | SUPPLIER_TABLES
TABLES: Final[dict[AccountKind, frozenset[str]]] = {
    AccountKind.STORE: STORE_TABLES,
    AccountKind.SUPPLIER: SUPPLIER_TABLES,
}
GUIDE_TABLES: Final[dict[AccountKind, frozenset[str]]] = {
    AccountKind.STORE: STORE_OWN_TABLES,
    AccountKind.SUPPLIER: SUPPLIER_TABLES,
}
GUIDE_FILES: Final[dict[GuideTopic, dict[AccountKind, tuple[str, ...]]]] = {
    "schema": {
        AccountKind.STORE: ("schema_common.md", "schema_store.md"),
        AccountKind.SUPPLIER: ("schema_common.md", "schema_supplier.md"),
    },
    "metrics": {
        AccountKind.STORE: ("metrics.md",),
        AccountKind.SUPPLIER: ("metrics.md",),
    },
    "examples": {
        AccountKind.STORE: ("examples_common.sql", "examples_store.sql"),
        AccountKind.SUPPLIER: ("examples_common.sql", "examples_supplier.sql"),
    },
}
SIDE_HEADERS: Final[dict[AccountKind, str]] = {
    AccountKind.STORE: (
        "Account side: STORE. Queryable tables: {tables}. Your own assortment and prices "
        "are in store_products and store_markups; supplier public offers are in "
        "market_catalog and market_offers. Supplier catalogue tables (market_listings, "
        "catalog_products, product_offers, products, vendors, price_lists) are not part of "
        "your side and return no rows for a store; never query them."
    ),
    AccountKind.SUPPLIER: (
        "Account side: SUPPLIER. Queryable tables: {tables}. Your catalogue and listings are "
        "in catalog_products, product_offers, market_listings, vendors and price_lists; the "
        "products view summarises your own listings. Store tables (store_products, "
        "store_markups, market_catalog, market_offers) are refused for a supplier; never "
        "query them."
    ),
}


def tables_for(kind: AccountKind | None) -> frozenset[str] | None:
    """The tables the account's side may query, or None outside store and supplier."""
    return None if kind is None else TABLES.get(kind)


def side_header(kind: AccountKind) -> str:
    """The role header shown before every handbook part."""
    return SIDE_HEADERS[kind].format(tables=", ".join(sorted(GUIDE_TABLES[kind])))


def handbook(topic: GuideTopic, kind: AccountKind) -> str:
    """The role-specific handbook part: the role header and its files, in order."""
    package = files("gorbusha.features.analytics.knowledge")
    parts = [
        package.joinpath(name).read_text(encoding="utf-8") for name in GUIDE_FILES[topic][kind]
    ]
    return side_header(kind) + "\n\n" + "\n\n".join(parts)


def all_handbook_texts() -> tuple[str, ...]:
    """Every model-facing handbook text, for the English model-facing check."""
    texts = [side_header(kind) for kind in TABLES]
    texts.extend(
        handbook(topic, kind) for topic in ("schema", "metrics", "examples") for kind in TABLES
    )
    return tuple(texts)
