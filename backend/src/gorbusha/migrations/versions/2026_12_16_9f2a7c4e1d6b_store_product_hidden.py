"""A bought product hidden from the store assortment keeps a hidden marker (2026-12-16)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "9f2a7c4e1d6b"
down_revision: str | None = "f8ac64020771"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "store_products"


def upgrade(scope: MigrationScope) -> None:
    """Add the moment a bought product was hidden from the store's assortment."""
    del scope
    op.add_column(TABLE, sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True))


def downgrade(scope: MigrationScope) -> None:
    """Drop the hidden marker."""
    del scope
    op.drop_column(TABLE, "hidden_at")
