"""A clarifying question can accept several options (ADR 0102, amended 2026-12-24).

Adds one column with a constant default: the table is not rewritten and the running release
ignores it.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "b7e3d1f9a4c6"
down_revision: str | None = "e4a7c2d9b6f1"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "agent_clarifications"


def upgrade(scope: MigrationScope) -> None:
    """Remember whether the question accepts several options."""
    del scope
    op.add_column(
        TABLE, sa.Column("allow_multiple", sa.Boolean(), server_default="false", nullable=False)
    )


def downgrade(scope: MigrationScope) -> None:
    """Forget it; a stored answer stays readable text."""
    del scope
    op.drop_column(TABLE, "allow_multiple")
