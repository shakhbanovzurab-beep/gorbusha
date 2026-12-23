"""Deleting a store's product finds its price lists by an index (ADR 0126).

The rows of `store_price_list_products` cascade from the product, and their keys start with
the price list or the company, so every deleted product read all of them: 200 products took
172 ms at 140 000 rows and take 4 ms with the index.
"""

from gorbusha.core.db.migration_indexes import create_index_concurrently, drop_index_concurrently
from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "e4a7c2d9b6f1"
down_revision: str | None = "d8f2b6c4a1e7"
branch_labels: str | None = None
depends_on: str | None = None

INDEX = "ix_store_price_list_products_product"


def upgrade(scope: MigrationScope) -> None:
    """Build the index while stores keep loading price lists."""
    del scope
    create_index_concurrently(INDEX, "store_price_list_products", ("product_id",))


def downgrade(scope: MigrationScope) -> None:
    """Drop the index."""
    del scope
    drop_index_concurrently(INDEX)
