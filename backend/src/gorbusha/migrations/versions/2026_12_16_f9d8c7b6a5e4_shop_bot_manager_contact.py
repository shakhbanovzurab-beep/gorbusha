"""Manager Telegram username, buyer username snapshots and sale buyer contacts (2026-12-16)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "f9d8c7b6a5e4"
down_revision: str | None = "b7e4d2c9a1f3"
branch_labels: str | None = None
depends_on: str | None = None

OLD_STATES = (
    "'browse', 'name', 'phone', 'address', 'confirm', 'ai', "
    "'profile_name', 'profile_username', 'profile_phone', 'profile_address'"
)
NEW_STATES = (
    "'browse', 'name', 'username', 'phone', 'address', 'confirm', 'ai', "
    "'profile_name', 'profile_username', 'profile_phone', 'profile_address'"
)


def upgrade(scope: MigrationScope) -> None:
    """Add the contact username of the manager and full buyer contacts on requests and sales."""
    del scope
    op.drop_constraint(op.f("ck_shop_sessions_state_known"), "shop_sessions", type_="check")
    op.create_check_constraint(
        op.f("ck_shop_sessions_state_known"), "shop_sessions", f"state IN ({NEW_STATES})"
    )
    op.add_column("shop_bot_settings", sa.Column("manager_username", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_shop_bot_settings_manager_username_length"),
        "shop_bot_settings",
        "manager_username IS NULL OR length(manager_username) <= 32",
    )
    op.add_column(
        "shop_orders",
        sa.Column("customer_username", sa.Text(), server_default="", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_shop_orders_customer_username_length"),
        "shop_orders",
        "length(customer_username) <= 64",
    )
    op.add_column("sales", sa.Column("customer_phone", sa.Text(), nullable=True))
    op.add_column("sales", sa.Column("customer_username", sa.Text(), nullable=True))
    op.add_column("sales", sa.Column("customer_address", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_sales_customer_phone_length"),
        "sales",
        "customer_phone IS NULL OR length(customer_phone) <= 32",
    )
    op.create_check_constraint(
        op.f("ck_sales_customer_username_length"),
        "sales",
        "customer_username IS NULL OR length(customer_username) <= 64",
    )
    op.create_check_constraint(
        op.f("ck_sales_customer_address_length"),
        "sales",
        "customer_address IS NULL OR length(customer_address) <= 500",
    )


def downgrade(scope: MigrationScope) -> None:
    """Remove the manager username and the buyer contact snapshots."""
    del scope
    op.execute(sa.text("UPDATE shop_sessions SET state = 'browse' WHERE state = 'username'"))
    op.drop_constraint(op.f("ck_shop_sessions_state_known"), "shop_sessions", type_="check")
    op.create_check_constraint(
        op.f("ck_shop_sessions_state_known"), "shop_sessions", f"state IN ({OLD_STATES})"
    )
    op.drop_constraint(op.f("ck_sales_customer_address_length"), "sales", type_="check")
    op.drop_constraint(op.f("ck_sales_customer_username_length"), "sales", type_="check")
    op.drop_constraint(op.f("ck_sales_customer_phone_length"), "sales", type_="check")
    op.drop_column("sales", "customer_address")
    op.drop_column("sales", "customer_username")
    op.drop_column("sales", "customer_phone")
    op.drop_constraint(
        op.f("ck_shop_orders_customer_username_length"), "shop_orders", type_="check"
    )
    op.drop_column("shop_orders", "customer_username")
    op.drop_constraint(
        op.f("ck_shop_bot_settings_manager_username_length"), "shop_bot_settings", type_="check"
    )
    op.drop_column("shop_bot_settings", "manager_username")
