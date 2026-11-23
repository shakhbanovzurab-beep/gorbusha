"""A draft is marked while it is being sent (G2.3)."""

from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "e3c4d5f6a7b8"
down_revision: str | None = "d2b3c4e5f6a7"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

STATUSES = "'open', 'sending', 'split'"
OLD = "'open', 'split'"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the short `sending` state between open and split."""
    del scope
    op.drop_constraint(op.f("ck_order_drafts_status_known"), "order_drafts", type_="check")
    op.create_check_constraint(
        op.f("ck_order_drafts_status_known"), "order_drafts", f"status IN ({STATUSES})"
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Return to the two draft states."""
    del scope
    op.drop_constraint(op.f("ck_order_drafts_status_known"), "order_drafts", type_="check")
    op.create_check_constraint(
        op.f("ck_order_drafts_status_known"), "order_drafts", f"status IN ({OLD})"
    )
