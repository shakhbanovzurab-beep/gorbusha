"""Memory, colour and country of a store product (2026-12-08)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "u5d6e7f8a9b0"
down_revision: str | None = "t4c5d6e7f8a9"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "store_products"


def upgrade(scope: MigrationScope) -> None:
    """Add the fields a price list carries beside the name and SKU."""
    del scope
    for column, length in (("memory", 40), ("color", 80), ("country", 80)):
        op.add_column(TABLE, sa.Column(column, sa.Text(), server_default="", nullable=False))
        op.create_check_constraint(
            op.f(f"ck_{TABLE}_{column}_length"),
            TABLE,
            f"length({column}) <= {length}",
        )


def downgrade(scope: MigrationScope) -> None:
    """Drop the product attributes."""
    del scope
    for column in ("country", "color", "memory"):
        op.drop_constraint(op.f(f"ck_{TABLE}_{column}_length"), TABLE, type_="check")
        op.drop_column(TABLE, column)
