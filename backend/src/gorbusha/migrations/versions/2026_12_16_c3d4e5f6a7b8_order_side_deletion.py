"""A deleted order is hidden only for the side that deleted it (2026-12-16)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "c3d4e5f6a7b8"
down_revision: str | None = "9f2a7c4e1d6b"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "orders"


def upgrade(scope: MigrationScope) -> None:
    """Add the store and supplier visibility markers to orders."""
    del scope
    op.add_column(TABLE, sa.Column("store_deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        TABLE, sa.Column("supplier_deleted_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade(scope: MigrationScope) -> None:
    """Drop the side visibility markers."""
    del scope
    op.drop_column(TABLE, "supplier_deleted_at")
    op.drop_column(TABLE, "store_deleted_at")
