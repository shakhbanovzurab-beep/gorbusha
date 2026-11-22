"""A member's saved catalogue filters and order (G1.6b)."""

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

revision: str = "e5dc3e7396c8"
down_revision: str | None = "da0d1f03e2d7"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create a member's saved views with company isolation."""
    op.create_table(
        "catalog_views",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "filters", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column(
            "sort", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("system", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_views")),
        sa.CheckConstraint(
            "length(name) BETWEEN 1 AND 120", name=op.f("ck_catalog_views_name_length")
        ),
        sa.UniqueConstraint(
            "org_id", "user_id", "name", name=op.f("uq_catalog_views_org_user_name")
        ),
    )
    op.create_index("ix_catalog_views_org_user", "catalog_views", ["org_id", "user_id"])
    enable_company_isolation("catalog_views")
    grant_to_application(scope, "catalog_views", APPLICATION_WRITES)
    grant_to_sweeper("catalog_views", ("SELECT",))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the saved views."""
    revoke_from_sweeper("catalog_views")
    revoke_from_application(scope, "catalog_views")
    disable_company_isolation("catalog_views")
    op.drop_index("ix_catalog_views_org_user", table_name="catalog_views")
    op.drop_table("catalog_views")
