"""The brand split of a supplier's sales in the daily projection (2026-12-07)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "p9e0f1a2b3c4"
down_revision: str | None = "o8d9e0f1a2b3"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

EMPTY_LIST = sa.text("'[]'::jsonb")


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the brand rows beside the category and product rows."""
    del scope
    op.add_column(
        "analytics_account_daily",
        sa.Column("top_brands", postgresql.JSONB(), server_default=EMPTY_LIST, nullable=False),
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the brand rows."""
    del scope
    op.drop_column("analytics_account_daily", "top_brands")
