"""A webhook delivery keeps the event payload it signs (G5.5)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "a2b3c4d5e6f7"
down_revision: str | None = "f1e2d3c4b5a6"
branch_labels: str | None = None
depends_on: str | None = None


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


def downgrade(scope: MigrationScope) -> None:
    del scope
    op.drop_column("webhook_deliveries", "payload")
