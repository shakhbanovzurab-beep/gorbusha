"""The buyer profile, profile dialog states and order sale snapshot fields (2026-12-16)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "e5f6a7b8c9d0"
down_revision: str | None = "c3d4e5f6a7b8"
branch_labels: str | None = None
depends_on: str | None = None

OLD_STATES = "'browse', 'name', 'phone', 'address', 'confirm', 'ai'"
NEW_STATES = (
    "'browse', 'name', 'phone', 'address', 'confirm', 'ai', "
    "'profile_name', 'profile_username', 'profile_phone', 'profile_address'"
)


def upgrade(scope: MigrationScope) -> None:
    """Add saved profile fields, profile steps and sale data on order items."""
    del scope
    op.add_column("shop_customers", sa.Column("name", sa.Text(), server_default="", nullable=False))
    op.add_column(
        "shop_customers", sa.Column("address", sa.Text(), server_default="", nullable=False)
    )
    op.create_check_constraint(
        op.f("ck_shop_customers_name_length"), "shop_customers", "length(name) <= 120"
    )
    op.create_check_constraint(
        op.f("ck_shop_customers_address_length"), "shop_customers", "length(address) <= 500"
    )
    op.execute(
        sa.text(
            "UPDATE shop_customers SET name = btrim(first_name || ' ' || coalesce(last_name, '')) "
            "WHERE name = ''"
        )
    )
    op.add_column(
        "shop_orders",
        sa.Column("bot_username", sa.Text(), server_default="", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_shop_orders_bot_username_length"), "shop_orders", "length(bot_username) <= 64"
    )
    op.add_column(
        "shop_order_items",
        sa.Column("cost", sa.Numeric(14, 2), server_default="0", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_shop_order_items_cost_not_negative"), "shop_order_items", "cost >= 0"
    )
    op.drop_constraint(op.f("ck_shop_sessions_state_known"), "shop_sessions", type_="check")
    op.create_check_constraint(
        op.f("ck_shop_sessions_state_known"), "shop_sessions", f"state IN ({NEW_STATES})"
    )


def downgrade(scope: MigrationScope) -> None:
    """Drop profile steps and sale snapshot fields."""
    del scope
    op.execute(
        sa.text(
            "UPDATE shop_sessions SET state = 'browse', payload = '{}'::jsonb "
            "WHERE state LIKE 'profile_%'"
        )
    )
    op.drop_constraint(op.f("ck_shop_sessions_state_known"), "shop_sessions", type_="check")
    op.create_check_constraint(
        op.f("ck_shop_sessions_state_known"), "shop_sessions", f"state IN ({OLD_STATES})"
    )
    op.drop_constraint(
        op.f("ck_shop_order_items_cost_not_negative"), "shop_order_items", type_="check"
    )
    op.drop_column("shop_order_items", "cost")
    op.drop_constraint(op.f("ck_shop_orders_bot_username_length"), "shop_orders", type_="check")
    op.drop_column("shop_orders", "bot_username")
    op.drop_constraint(op.f("ck_shop_customers_address_length"), "shop_customers", type_="check")
    op.drop_constraint(op.f("ck_shop_customers_name_length"), "shop_customers", type_="check")
    op.drop_column("shop_customers", "address")
    op.drop_column("shop_customers", "name")
