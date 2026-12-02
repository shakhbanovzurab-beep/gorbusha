"""The Telegram showcase: settings, customers, baskets, requests and dialog state.

Every row is account-scoped. A request is not a purchase order or a sale; the manager
confirms it outside the marketplace. The cart and checkout state survive a restart.
"""

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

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
    run_ddl,
    runs_in,
)

revision: str = "e1f2a3b4c5d6"
down_revision: str | None = "d4e5f6a7b8c9"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

CART_STATES = "'open', 'ordered'"
ORDER_STATES = "'new', 'confirmed', 'packed', 'shipped', 'done', 'cancelled'"
SESSION_STATES = "'browse', 'name', 'phone', 'address', 'confirm'"
GRANT_SEQUENCE = "GRANT USAGE, SELECT ON SEQUENCE %(sequence)s TO %(role)s"
TABLES = (
    "shop_bot_settings",
    "shop_customers",
    "shop_carts",
    "shop_cart_items",
    "shop_orders",
    "shop_order_items",
    "shop_sessions",
)


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def moment(name: str, *, default_now: bool = False, nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=nullable,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the showcase tables with company isolation and one request sequence."""
    _tables()
    for table in TABLES:
        enable_company_isolation(table, column="account_id")
        grant_to_application(scope, table, APPLICATION_WRITES)
        grant_to_sweeper(table, ("SELECT",))
    op.execute(
        sa.text("CREATE SEQUENCE shop_order_number_seq START WITH 1 INCREMENT BY 1 NO CYCLE")
    )
    run_ddl(GRANT_SEQUENCE, sequence="shop_order_number_seq", role=scope.application_role)


def _tables() -> None:
    _settings_table()
    _customers_table()
    _carts_table()
    _cart_items_table()
    _orders_table()
    _order_items_table()
    _sessions_table()


def _settings_table() -> None:
    op.create_table(
        "shop_bot_settings",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("title", sa.Text(), server_default="", nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("manager_chat_id", sa.Text(), nullable=True),
        sa.Column("contact_phone", sa.Text(), server_default="", nullable=False),
        sa.Column("payment_terms", sa.Text(), server_default="", nullable=False),
        sa.Column("delivery_terms", sa.Text(), server_default="", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("account_id", name=op.f("pk_shop_bot_settings")),
        check("shop_bot_settings", "length(title) <= 120", "title_length"),
        check("shop_bot_settings", "length(description) <= 2000", "description_length"),
        check("shop_bot_settings", "length(contact_phone) <= 32", "phone_length"),
        check("shop_bot_settings", "length(payment_terms) <= 1000", "payment_length"),
        check("shop_bot_settings", "length(delivery_terms) <= 1000", "delivery_length"),
    )


def _customers_table() -> None:
    op.create_table(
        "shop_customers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.Text(), nullable=True),
        sa.Column("first_name", sa.Text(), server_default="", nullable=False),
        sa.Column("last_name", sa.Text(), nullable=True),
        sa.Column("phone", sa.Text(), nullable=True),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shop_customers")),
        sa.UniqueConstraint(
            "account_id", "telegram_user_id", name=op.f("uq_shop_customers_person")
        ),
        check("shop_customers", "length(first_name) <= 120", "first_name_length"),
        check("shop_customers", "length(username) <= 64", "username_length"),
    )
    op.create_index("ix_shop_customers_account", "shop_customers", ["account_id", "updated_at"])


def _carts_table() -> None:
    op.create_table(
        "shop_carts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), server_default="open", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shop_carts")),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["shop_customers.id"],
            name=op.f("fk_shop_carts_customer"),
            ondelete="CASCADE",
        ),
        check("shop_carts", f"status IN ({CART_STATES})", "status_known"),
    )
    op.create_index("ix_shop_carts_account", "shop_carts", ["account_id"])
    op.create_index(
        "uq_shop_carts_open",
        "shop_carts",
        ["customer_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )


def _cart_items_table() -> None:
    op.create_table(
        "shop_cart_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("cart_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("ref", sa.Text(), nullable=False),
        sa.Column("sku", sa.Text(), server_default="", nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("price", sa.Numeric(14, 2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("currency", sa.Text(), server_default="RUB", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shop_cart_items")),
        sa.ForeignKeyConstraint(
            ["cart_id"], ["shop_carts.id"], name=op.f("fk_shop_cart_items_cart"), ondelete="CASCADE"
        ),
        sa.UniqueConstraint("cart_id", "ref", name=op.f("uq_shop_cart_items_ref")),
        check("shop_cart_items", "quantity BETWEEN 1 AND 9999", "quantity_range"),
        check("shop_cart_items", "price >= 0", "price_not_negative"),
        check("shop_cart_items", "length(currency) = 3", "currency_length"),
    )
    op.create_index("ix_shop_cart_items_cart", "shop_cart_items", ["cart_id"])


def _orders_table() -> None:
    op.create_table(
        "shop_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Text(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), server_default="new", nullable=False),
        sa.Column("customer_name", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=False),
        sa.Column("address", sa.Text(), server_default="", nullable=False),
        sa.Column("comment", sa.Text(), server_default="", nullable=False),
        sa.Column("total", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.Text(), server_default="RUB", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shop_orders")),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["shop_customers.id"],
            name=op.f("fk_shop_orders_customer"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("number", name=op.f("uq_shop_orders_number")),
        check("shop_orders", f"status IN ({ORDER_STATES})", "status_known"),
        check("shop_orders", "total >= 0", "total_not_negative"),
    )
    op.create_index(
        "ix_shop_orders_account_status", "shop_orders", ["account_id", "status", "created_at"]
    )
    op.create_index("ix_shop_orders_customer", "shop_orders", ["customer_id", "created_at"])


def _order_items_table() -> None:
    op.create_table(
        "shop_order_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.Text(), server_default="", nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("price", sa.Numeric(14, 2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("currency", sa.Text(), server_default="RUB", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shop_order_items")),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["shop_orders.id"],
            name=op.f("fk_shop_order_items_order"),
            ondelete="CASCADE",
        ),
        check("shop_order_items", "quantity BETWEEN 1 AND 9999", "quantity_range"),
        check("shop_order_items", "price >= 0", "price_not_negative"),
    )
    op.create_index("ix_shop_order_items_order", "shop_order_items", ["order_id"])


def _sessions_table() -> None:
    op.create_table(
        "shop_sessions",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("payload", JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("account_id", "telegram_user_id", name=op.f("pk_shop_sessions")),
        check("shop_sessions", f"state IN ({SESSION_STATES})", "state_known"),
        check("shop_sessions", "length(payload::text) <= 8000", "payload_length"),
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the showcase tables and their sequence."""
    op.execute(sa.text("DROP SEQUENCE shop_order_number_seq"))
    for table in reversed(TABLES):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        disable_company_isolation(table)
    op.drop_table("shop_sessions")
    op.drop_table("shop_order_items")
    op.drop_table("shop_orders")
    op.drop_table("shop_cart_items")
    op.drop_table("shop_carts")
    op.drop_table("shop_customers")
    op.drop_table("shop_bot_settings")
