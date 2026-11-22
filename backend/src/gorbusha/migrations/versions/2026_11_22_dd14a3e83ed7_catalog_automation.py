"""Manual catalogue recalculation settings and run history (G1.7)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    EVERY_HOME,
    MigrationScope,
    disable_company_isolation,
    enable_company_isolation,
    grant_to_application,
    grant_to_sweeper,
    revoke_from_application,
    revoke_from_sweeper,
    runs_in,
)

revision: str = "dd14a3e83ed7"
down_revision: str | None = "9e8ad8507a42"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the settings row and the run history."""
    op.create_table(
        "catalog_automation",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("auto_update", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("schedule", sa.Text(), server_default="off", nullable=False),
        sa.Column("recalc", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("new_items", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("notify", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("threshold", sa.Integer(), server_default="0", nullable=False),
        sa.Column("notify_new_vendors", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("org_id", name=op.f("pk_catalog_automation")),
        sa.CheckConstraint(
            "threshold BETWEEN 0 AND 100", name=op.f("ck_catalog_automation_threshold_range")
        ),
        sa.CheckConstraint(
            "length(schedule) <= 32", name=op.f("ck_catalog_automation_schedule_length")
        ),
    )
    op.create_table(
        "catalog_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("action", sa.Text(), server_default="recalculate", nullable=False),
        sa.Column("ok", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_runs")),
        sa.CheckConstraint(
            "length(action) BETWEEN 1 AND 32", name=op.f("ck_catalog_runs_action_length")
        ),
        sa.CheckConstraint(
            "detail IS NULL OR length(detail) <= 500", name=op.f("ck_catalog_runs_detail_length")
        ),
    )
    op.create_index("ix_catalog_runs_org_at", "catalog_runs", ["org_id", "at"])
    for table in ("catalog_automation", "catalog_runs"):
        enable_company_isolation(table)
        grant_to_application(scope, table, APPLICATION_WRITES)
        grant_to_sweeper(table, ("SELECT",))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the settings and the run history."""
    for table in ("catalog_runs", "catalog_automation"):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        disable_company_isolation(table)
    op.drop_index("ix_catalog_runs_org_at", table_name="catalog_runs")
    op.drop_table("catalog_runs")
    op.drop_table("catalog_automation")
