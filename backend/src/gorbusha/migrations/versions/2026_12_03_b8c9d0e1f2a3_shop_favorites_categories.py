"""Favorites of a buyer and the store's own categories (G11.1, G5.8)."""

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

revision: str = "b8c9d0e1f2a3"
down_revision: str | None = "a7b8c9d0e1f2"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLE = "shop_favorites"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the store's category and the buyer's favorites with company isolation."""
    op.add_column(
        "store_products",
        sa.Column("category", sa.Text(), server_default="", nullable=False),
    )
    op.create_check_constraint(
        "ck_store_products_category_length", "store_products", "length(category) <= 120"
    )
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("ref", sa.Text(), nullable=False),
        sa.Column("sku", sa.Text(), server_default="", nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("price", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.Text(), server_default="RUB", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shop_favorites")),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["shop_customers.id"],
            name=op.f("fk_shop_favorites_customer"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("customer_id", "ref", name=op.f("uq_shop_favorites_customer_ref")),
        sa.CheckConstraint("length(ref) BETWEEN 1 AND 120", name=op.f("ck_shop_favorites_ref")),
        sa.CheckConstraint("length(name) BETWEEN 1 AND 300", name=op.f("ck_shop_favorites_name")),
        sa.CheckConstraint("price >= 0", name=op.f("ck_shop_favorites_price")),
        sa.CheckConstraint("length(currency) = 3", name=op.f("ck_shop_favorites_currency")),
    )
    op.create_index("ix_shop_favorites_account", TABLE, ["account_id", "created_at"])
    enable_company_isolation(TABLE, column="account_id")
    grant_to_application(scope, TABLE, APPLICATION_WRITES)
    grant_to_sweeper(TABLE, ("SELECT",))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the favorites and the store's category."""
    revoke_from_sweeper(TABLE)
    revoke_from_application(scope, TABLE)
    disable_company_isolation(TABLE)
    op.drop_index("ix_shop_favorites_account", table_name=TABLE)
    op.drop_table(TABLE)
    op.drop_constraint("ck_store_products_category_length", "store_products", type_="check")
    op.drop_column("store_products", "category")
