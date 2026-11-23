"""A webhook delivery keeps the event payload it signs (G5.5)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "a2b3c4d5e6f7"
down_revision: str | None = "f1e2d3c4b5a6"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    del scope
    op.add_column(
        "webhook_deliveries",
        sa.Column(
            "payload",
            sa.dialects.postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    del scope
    op.drop_column("webhook_deliveries", "payload")
