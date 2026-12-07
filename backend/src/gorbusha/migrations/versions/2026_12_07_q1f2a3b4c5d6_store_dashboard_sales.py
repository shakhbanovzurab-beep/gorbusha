"""The store's sales count and pending order positions in its daily row (2026-12-07)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "q1f2a3b4c5d6"
down_revision: str | None = "p9e0f1a2b3c4"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the paid-sale count and the positions waiting in orders."""
    del scope
    op.add_column(
        "analytics_account_daily",
        sa.Column("sales", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "analytics_account_daily",
        sa.Column("pending_positions", sa.Integer(), server_default="0", nullable=False),
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the two counters."""
    del scope
    op.drop_column("analytics_account_daily", "pending_positions")
    op.drop_column("analytics_account_daily", "sales")
