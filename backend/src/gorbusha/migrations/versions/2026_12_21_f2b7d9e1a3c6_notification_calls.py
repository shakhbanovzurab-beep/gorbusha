"""Push about calls: its own switch and a time after which a push is useless (ADR 0112).

`notification_preferences.calls` starts switched on, like the others. `push_deliveries`
admits the `calls` category and gains `expires_at`: a ring that waited in the queue past the
end of the ringing is dropped, not sent.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "f2b7d9e1a3c6"
down_revision: str | None = "e6a1c4d8f2b7"
branch_labels: str | None = None
depends_on: str | None = None

DELIVERIES = "push_deliveries"
CATEGORY = "ck_push_deliveries_category_known"
BEFORE = "category IN ('messages', 'orders', 'support', 'announcements')"
AFTER = "category IN ('messages', 'calls', 'orders', 'support', 'announcements')"


def upgrade(scope: MigrationScope) -> None:
    """Add the switch, the category and the expiry."""
    del scope
    op.add_column(
        "notification_preferences",
        sa.Column("calls", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column(DELIVERIES, sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint(op.f(CATEGORY), DELIVERIES, type_="check")
    op.create_check_constraint(op.f(CATEGORY), DELIVERIES, AFTER)


def downgrade(scope: MigrationScope) -> None:
    """Drop the call pushes, then the switch, the category and the expiry."""
    del scope
    op.execute("DELETE FROM push_deliveries WHERE category = 'calls'")
    op.drop_constraint(op.f(CATEGORY), DELIVERIES, type_="check")
    op.create_check_constraint(op.f(CATEGORY), DELIVERIES, BEFORE)
    op.drop_column(DELIVERIES, "expires_at")
    op.drop_column("notification_preferences", "calls")
