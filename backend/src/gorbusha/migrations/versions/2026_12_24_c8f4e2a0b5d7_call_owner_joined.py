"""When a call's owner first joined it: the meeting goes on since then (meetings plan §3.5).

Adds one nullable column: the table is not rewritten and the running release ignores it.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "c8f4e2a0b5d7"
down_revision: str | None = "b7e3d1f9a4c6"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "room_calls"


def upgrade(scope: MigrationScope) -> None:
    """Remember the owner's first join."""
    del scope
    op.add_column(TABLE, sa.Column("owner_joined_at", sa.DateTime(timezone=True), nullable=True))


def downgrade(scope: MigrationScope) -> None:
    """Forget it."""
    del scope
    op.drop_column(TABLE, "owner_joined_at")
