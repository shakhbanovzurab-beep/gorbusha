"""The showcase's AI assistant: buyer consent and the dialog's AI step."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "a7b8c9d0e1f2"
down_revision: str | None = "e1f2a3b4c5d6"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

OLD_STATES = "'browse', 'name', 'phone', 'address', 'confirm'"
NEW_STATES = "'browse', 'name', 'phone', 'address', 'confirm', 'ai'"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the buyer's AI consent and the assistant's dialog state."""
    del scope
    op.add_column(
        "shop_customers",
        sa.Column("ai_consent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.drop_constraint(op.f("ck_shop_sessions_state_known"), "shop_sessions", type_="check")
    op.create_check_constraint(
        op.f("ck_shop_sessions_state_known"),
        "shop_sessions",
        f"state IN ({NEW_STATES})",
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the AI step and the consent; a buyer keeps the rest of their data."""
    del scope
    op.drop_constraint(op.f("ck_shop_sessions_state_known"), "shop_sessions", type_="check")
    op.create_check_constraint(
        op.f("ck_shop_sessions_state_known"),
        "shop_sessions",
        f"state IN ({OLD_STATES})",
    )
    op.drop_column("shop_customers", "ai_consent_at")
