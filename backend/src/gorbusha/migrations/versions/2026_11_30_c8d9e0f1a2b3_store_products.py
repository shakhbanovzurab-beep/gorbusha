"""The store's own products: manual items and settings for bought goods (G11.1).

A row is either a manual item (`product_id` is null, `manual` true, SKU and name are set)
or the store's retail price and stock correction for a bought product (`product_id` is
set, `manual` false). The read model joins both with the store's delivered orders and
paid sales; the table itself holds only the store's own decisions.
"""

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

revision: str = "c8d9e0f1a2b3"
down_revision: str | None = "a6b7c8d9e0f1"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLE = "store_products"


def check(sql: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(sql, name=op.f(f"ck_{TABLE}_{name}"))


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the store products with company isolation and grants."""
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=True),
        sa.Column("sku", sa.Text(), nullable=True),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("supplier_name", sa.Text(), nullable=True),
        sa.Column("purchase_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("retail_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("stock_adjustment", sa.Integer(), server_default="0", nullable=False),
        sa.Column("manual", sa.Boolean(), server_default=sa.false(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_products")),
        sa.UniqueConstraint("org_id", "product_id", name=op.f("uq_store_products_org_product")),
        sa.UniqueConstraint("org_id", "sku", name=op.f("uq_store_products_org_sku")),
        check("sku IS NULL OR length(sku) BETWEEN 1 AND 120", "sku_length"),
        check("name IS NULL OR length(name) BETWEEN 1 AND 300", "name_length"),
        check("supplier_name IS NULL OR length(supplier_name) <= 120", "supplier_length"),
        check("purchase_price IS NULL OR purchase_price >= 0", "purchase_not_negative"),
        check("retail_price IS NULL OR retail_price >= 0", "retail_not_negative"),
        check("stock_adjustment BETWEEN -999999 AND 999999", "stock_adjustment_range"),
        check("manual = (product_id IS NULL)", "manual_has_no_product"),
        check("NOT manual OR (sku IS NOT NULL AND name IS NOT NULL)", "manual_fields"),
    )
    op.create_index("ix_store_products_org_name", TABLE, ["org_id", "name"])
    enable_company_isolation(TABLE)
    grant_to_application(scope, TABLE, APPLICATION_WRITES)
    grant_to_sweeper(TABLE, ("SELECT",))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the store products and their grants."""
    revoke_from_sweeper(TABLE)
    revoke_from_application(scope, TABLE)
    disable_company_isolation(TABLE)
    op.drop_index("ix_store_products_org_name", table_name=TABLE)
    op.drop_table(TABLE)
