"""The catalogue tables of each account and their isolation (G1.1).

Vendors, price lists and imports are the supplier's private side. Products and offers merge
the lists, markup rules and overrides turn the best purchase into a sale price, and the market
listing is the only row a store reads. Every table carries company isolation and the
The application role writes. The sweep role may read.
"""

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    EVERY_HOME,
    MigrationScope,
    disable_company_isolation,
    enable_company_isolation,
    grant_to_application,
    grant_to_sweeper,
    revoke_from_application,
    revoke_from_sweeper,
    runs_in,
)

revision: str = "bcb26b4b0ac8"
down_revision: str | None = "6022ff0f98af"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

KINDS = "'price', 'preorder', 'stock'"
STATUSES = "'processing', 'ready', 'failed'"
PLACE_KINDS = "'country', 'category'"
MARKUP_SCOPES = "'all', 'category', 'vendor', 'product'"
MARKUP_KINDS = "'percent', 'fixed'"
TABLES = (
    "vendors",
    "price_lists",
    "price_list_imports",
    "catalog_products",
    "product_offers",
    "markup_rules",
    "markup_overrides",
    "market_listings",
)


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    """A check constraint named by the project's convention."""
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def moment(name: str, *, default_now: bool = False, nullable: bool = False) -> sa.Column[Any]:
    """A timestamp with a time zone."""
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=nullable,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the tables, their indexes, company isolation and grants."""
    create_vendors()
    create_price_lists()
    create_imports()
    create_products()
    create_offers()
    create_markup()
    create_listings()
    for table in TABLES:
        enable_company_isolation(table)
        grant_to_application(scope, table, APPLICATION_WRITES)
        grant_to_sweeper(table, ("SELECT",))


def create_vendors() -> None:
    """Upstream vendors, unique by normalized name inside an account."""
    op.create_table(
        "vendors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("normalized_name", sa.Text(), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vendors")),
        check("vendors", "length(name) BETWEEN 1 AND 120", "name_length"),
        check("vendors", "length(normalized_name) BETWEEN 1 AND 120", "normalized_length"),
        sa.UniqueConstraint("org_id", "normalized_name", name=op.f("uq_vendors_org_normalized")),
    )
    op.create_index("ix_vendors_org", "vendors", ["org_id"])


def create_price_lists() -> None:
    """Uploaded files and their import status."""
    op.create_table(
        "price_lists",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("vendor_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), server_default="price", nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("file_key", sa.Text(), nullable=False),
        sa.Column("file_size", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("comment", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.Text(), server_default="processing", nullable=False),
        sa.Column("items_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_code", sa.Text(), nullable=True),
        moment("uploaded_at", default_now=True, nullable=False),
        moment("processed_at", nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_price_lists")),
        sa.ForeignKeyConstraint(
            ["vendor_id"],
            ["vendors.id"],
            name=op.f("fk_price_lists_vendor_id_vendors"),
            ondelete="RESTRICT",
        ),
        check("price_lists", f"kind IN ({KINDS})", "kind_known"),
        check("price_lists", f"status IN ({STATUSES})", "status_known"),
        check("price_lists", "file_size >= 0", "file_size_not_negative"),
        check("price_lists", "items_count >= 0", "items_count_not_negative"),
        check("price_lists", "length(file_name) BETWEEN 1 AND 500", "file_name_length"),
        check("price_lists", "length(file_key) BETWEEN 1 AND 1024", "file_key_length"),
        check("price_lists", "length(comment) <= 2000", "comment_length"),
    )
    op.create_index("ix_price_lists_org_vendor", "price_lists", ["org_id", "vendor_id"])
    op.create_index("ix_price_lists_org_status", "price_lists", ["org_id", "status"])


def create_imports() -> None:
    """One parse run of a price list."""
    op.create_table(
        "price_list_imports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("price_list_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), server_default="processing", nullable=False),
        sa.Column(
            "stats", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column(
            "errors", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        moment("started_at", default_now=True, nullable=False),
        moment("finished_at", nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_price_list_imports")),
        sa.ForeignKeyConstraint(
            ["price_list_id"],
            ["price_lists.id"],
            name=op.f("fk_price_list_imports_price_list_id_price_lists"),
            ondelete="CASCADE",
        ),
        check("price_list_imports", f"status IN ({STATUSES})", "status_known"),
    )
    op.create_index(
        "ix_price_list_imports_list",
        "price_list_imports",
        ["org_id", "price_list_id", "started_at"],
    )


def create_products() -> None:
    """One canonical product per account."""
    op.create_table(
        "catalog_products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("brand", sa.Text(), nullable=False),
        sa.Column("storage", sa.Text(), nullable=True),
        sa.Column("category", sa.Text(), server_default="accessories", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_products")),
        sa.UniqueConstraint("org_id", "key", name=op.f("uq_catalog_products_org_key")),
        check("catalog_products", "length(key) BETWEEN 1 AND 400", "key_length"),
        check("catalog_products", "length(name) BETWEEN 1 AND 300", "name_length"),
        check("catalog_products", "length(brand) <= 120", "brand_length"),
        check(
            "catalog_products",
            "storage IS NULL OR length(storage) <= 32",
            "storage_length",
        ),
    )
    op.create_index("ix_catalog_products_org_category", "catalog_products", ["org_id", "category"])


def create_offers() -> None:
    """One vendor price for a product from one price list."""
    op.create_table(
        "product_offers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("price_list_id", sa.Uuid(), nullable=False),
        sa.Column("vendor_id", sa.Uuid(), nullable=False),
        sa.Column("price", sa.Numeric(14, 2), nullable=False),
        sa.Column("place_kind", sa.Text(), nullable=True),
        sa.Column("place_code", sa.Text(), nullable=True),
        sa.Column("place_emoji", sa.Text(), nullable=True),
        sa.Column("stock", sa.Integer(), nullable=True),
        sa.Column("sku", sa.Text(), nullable=True),
        moment("uploaded_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_offers")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["catalog_products.id"],
            name=op.f("fk_product_offers_product_id_catalog_products"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["price_list_id"],
            ["price_lists.id"],
            name=op.f("fk_product_offers_price_list_id_price_lists"),
            ondelete="CASCADE",
        ),
        check("product_offers", "price >= 0", "price_not_negative"),
        check("product_offers", "stock IS NULL OR stock >= 0", "stock_not_negative"),
        check(
            "product_offers",
            f"place_kind IS NULL OR place_kind IN ({PLACE_KINDS})",
            "place_kind_known",
        ),
        check(
            "product_offers",
            "(place_kind = 'country') = (place_code IS NOT NULL)",
            "country_has_code",
        ),
        check(
            "product_offers",
            "(place_kind = 'category') = (place_emoji IS NOT NULL)",
            "category_has_emoji",
        ),
        check(
            "product_offers",
            "place_kind IS NOT NULL OR (place_code IS NULL AND place_emoji IS NULL)",
            "place_without_kind_empty",
        ),
    )
    op.create_index(
        "ix_product_offers_org_product_price",
        "product_offers",
        ["org_id", "product_id", "price"],
    )
    op.create_index("ix_product_offers_org_sku", "product_offers", ["org_id", "sku"])
    op.create_index("ix_product_offers_org_list", "product_offers", ["org_id", "price_list_id"])


def create_markup() -> None:
    """Markup rules and per-product overrides."""
    op.create_table(
        "markup_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("target", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("value", sa.Numeric(14, 2), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("priority", sa.Integer(), server_default="0", nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_markup_rules")),
        check("markup_rules", f"scope IN ({MARKUP_SCOPES})", "scope_known"),
        check("markup_rules", f"kind IN ({MARKUP_KINDS})", "kind_known"),
        check("markup_rules", "value >= 0", "value_not_negative"),
        check("markup_rules", "priority >= 0", "priority_not_negative"),
    )
    op.create_index(
        "ix_markup_rules_org_scope_target", "markup_rules", ["org_id", "scope", "target"]
    )
    op.create_table(
        "markup_overrides",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("value", sa.Numeric(14, 2), nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("org_id", "product_id", name=op.f("pk_markup_overrides")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["catalog_products.id"],
            name=op.f("fk_markup_overrides_product_id_catalog_products"),
            ondelete="CASCADE",
        ),
        check("markup_overrides", f"kind IN ({MARKUP_KINDS})", "kind_known"),
        check("markup_overrides", "value >= 0", "value_not_negative"),
    )


def create_listings() -> None:
    """The market row: the best purchase, the sale price and the stock."""
    op.create_table(
        "market_listings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("best_offer_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("brand", sa.Text(), nullable=False),
        sa.Column("purchase_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("sale_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("stock", sa.Integer(), nullable=True),
        sa.Column("sku", sa.Text(), nullable=True),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("currency", sa.Text(), server_default="RUB", nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_market_listings")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["catalog_products.id"],
            name=op.f("fk_market_listings_product_id_catalog_products"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("org_id", "product_id", name=op.f("uq_market_listings_org_product")),
        check("market_listings", "purchase_price >= 0", "purchase_not_negative"),
        check("market_listings", "sale_price >= 0", "sale_not_negative"),
        check("market_listings", "stock IS NULL OR stock >= 0", "stock_not_negative"),
        check("market_listings", "length(currency) = 3", "currency_length"),
    )
    op.create_index(
        "ix_market_listings_category_sale", "market_listings", ["category", "sale_price"]
    )
    op.create_index("ix_market_listings_sale", "market_listings", ["sale_price"])
    op.create_index(
        "ix_market_listings_name_trgm",
        "market_listings",
        ["name"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_market_listings_brand_trgm",
        "market_listings",
        ["brand"],
        postgresql_using="gin",
        postgresql_ops={"brand": "gin_trgm_ops"},
    )
    op.create_index("ix_market_listings_org", "market_listings", ["org_id"])


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the catalogue tables and their isolation in reverse dependency order."""
    for table in reversed(TABLES):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        disable_company_isolation(table)
    for table in reversed(TABLES):
        op.drop_table(table)
