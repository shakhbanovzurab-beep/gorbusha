"""Server-built catalogue exports (G1.6c)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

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

revision: str = "9e8ad8507a42"
down_revision: str | None = "e5dc3e7396c8"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the export jobs with company isolation."""
    op.create_table(
        "catalog_exports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.Text(), server_default="queued", nullable=False),
        sa.Column("format", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), server_default="all", nullable=False),
        sa.Column(
            "filters", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column(
            "keys", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "fields", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("object_key", sa.Text(), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_exports")),
        sa.CheckConstraint(
            "state IN ('queued', 'running', 'ready', 'failed')",
            name=op.f("ck_catalog_exports_state_known"),
        ),
        sa.CheckConstraint(
            "format IN ('csv', 'xlsx', 'md')",
            name=op.f("ck_catalog_exports_format_known"),
        ),
        sa.CheckConstraint(
            "scope IN ('all', 'filtered', 'selected')",
            name=op.f("ck_catalog_exports_scope_known"),
        ),
        sa.CheckConstraint(
            "size_bytes IS NULL OR size_bytes >= 0",
            name=op.f("ck_catalog_exports_size_not_negative"),
        ),
    )
    op.create_index(
        "ix_catalog_exports_org_user", "catalog_exports", ["org_id", "user_id", "created_at"]
    )
    enable_company_isolation("catalog_exports")
    grant_to_application(scope, "catalog_exports", APPLICATION_WRITES)
    grant_to_sweeper("catalog_exports", ("SELECT",))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the export jobs."""
    revoke_from_sweeper("catalog_exports")
    revoke_from_application(scope, "catalog_exports")
    disable_company_isolation("catalog_exports")
    op.drop_index("ix_catalog_exports_org_user", table_name="catalog_exports")
    op.drop_table("catalog_exports")
