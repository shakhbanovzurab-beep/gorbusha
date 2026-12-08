"""The store's own product categories (2026-12-08)."""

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

revision: str = "t4c5d6e7f8a9"
down_revision: str | None = "s3b4c5d6e7f8"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLE = "store_product_categories"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the categories a store manages beside its imported product groups."""
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_product_categories")),
        sa.UniqueConstraint("org_id", "name", name=op.f("uq_store_product_categories_org_name")),
        sa.CheckConstraint(
            "length(name) BETWEEN 1 AND 120", name=op.f("ck_store_product_categories_name")
        ),
    )
    op.create_index("ix_store_product_categories_org_name", TABLE, ["org_id", "name"])
    enable_company_isolation(TABLE)
    grant_to_application(scope, TABLE, APPLICATION_WRITES)
    grant_to_sweeper(TABLE, ("SELECT",))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the store's categories."""
    revoke_from_sweeper(TABLE)
    revoke_from_application(scope, TABLE)
    disable_company_isolation(TABLE)
    op.drop_index("ix_store_product_categories_org_name", table_name=TABLE)
    op.drop_table(TABLE)
