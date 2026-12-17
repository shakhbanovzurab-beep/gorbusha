"""Search and join indexes for the store market and supplier catalogue (2026-12-16)."""

from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "32828de7a6a3"
down_revision: str | None = "f9d8c7b6a5e4"
branch_labels: str | None = None
depends_on: str | None = None

TRIGRAM: tuple[tuple[str, str, str], ...] = (
    ("catalog_products", "ix_catalog_products_brand_trgm", "brand"),
    ("catalog_products", "ix_catalog_products_name_trgm", "name"),
    ("market_listings", "ix_market_listings_sku_trgm", "sku"),
    ("product_offers", "ix_product_offers_sku_trgm", "sku"),
)
BTREE: tuple[tuple[str, str, str], ...] = (
    ("catalog_products", "ix_catalog_products_key", "key"),
    ("market_listings", "ix_market_listings_product", "product_id"),
)

SORT: tuple[tuple[str, str, str, str], ...] = (
    ("catalog_products", "ix_catalog_products_name_id", "name", "id"),
    ("market_listings", "ix_market_listings_sale_id", "sale_price", "id"),
    ("market_listings", "ix_market_listings_stock_id", "stock", "id"),
    ("market_listings", "ix_market_listings_updated_id", "updated_at", "id"),
)


def upgrade(scope: MigrationScope) -> None:
    """Add the key and product joins and the SKU trigram searches."""
    del scope
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    for table, name, column in TRIGRAM:
        op.create_index(
            name, table, [column], postgresql_using="gin", postgresql_ops={column: "gin_trgm_ops"}
        )
    for table, name, column in BTREE:
        op.create_index(name, table, [column])
    for table, name, first, second in SORT:
        op.create_index(name, table, [first, second])


def downgrade(scope: MigrationScope) -> None:
    """Drop these indexes; the data stays untouched."""
    del scope
    for table, name, *_columns in (*TRIGRAM, *BTREE, *SORT):
        op.drop_index(name, table_name=table)
