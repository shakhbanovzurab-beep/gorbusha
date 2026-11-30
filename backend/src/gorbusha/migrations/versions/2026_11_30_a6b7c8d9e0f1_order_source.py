"""Where a store placed an order: its panel or the open API.

The supplier's sales section splits the incoming orders by origin. Every row written before
this migration came from the cabinet, so the column defaults to `cabinet` and the existing
rows read that way without a rewrite.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "a6b7c8d9e0f1"
down_revision: str | None = "f5a6b7c8d9e0"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

SOURCES = "'cabinet', 'api'"
CHECK = "ck_orders_source_known"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the order source and its check."""
    del scope
    op.add_column(
        "orders",
        sa.Column("source", sa.Text(), server_default="cabinet", nullable=False),
    )
    op.create_check_constraint(op.f(CHECK), "orders", f"source IN ({SOURCES})")


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the check and the column."""
    del scope
    op.drop_constraint(op.f(CHECK), "orders", type_="check")
    op.drop_column("orders", "source")
