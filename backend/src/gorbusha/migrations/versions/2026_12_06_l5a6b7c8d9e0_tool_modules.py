"""Account work-tool settings for cross-device sync (ADR 0083)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "l5a6b7c8d9e0"
down_revision: str | None = "k4f5a6b7c8d9"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLE = "organizations"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the JSON map of switched-off tools; an empty map means every tool is on."""
    op.add_column(
        TABLE,
        sa.Column(
            "tool_modules",
            JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the tool map."""
    op.drop_column(TABLE, "tool_modules")
