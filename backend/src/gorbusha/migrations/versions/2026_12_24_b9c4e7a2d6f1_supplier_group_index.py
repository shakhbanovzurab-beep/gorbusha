"""The products' key to a supplier's group is indexed (ADR 0126, ADR 0128).

A step of its own: the index is built while the products are read and written, and a failed
build is retried without repeating the steps before it.
"""

from gorbusha.core.db.migration_indexes import (
    create_index_concurrently,
    drop_index_concurrently,
)
from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "b9c4e7a2d6f1"
down_revision: str | None = "e4a1d8c3b7f5"
branch_labels: str | None = None
depends_on: str | None = None

INDEX = "ix_catalog_products_supplier_group_id"


def upgrade(scope: MigrationScope) -> None:
    """Build the index."""
    del scope
    create_index_concurrently(INDEX, "catalog_products", ["supplier_group_id"])


def downgrade(scope: MigrationScope) -> None:
    """Drop the index."""
    del scope
    drop_index_concurrently(INDEX)
