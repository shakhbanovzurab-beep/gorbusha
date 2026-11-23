"""A store's consumer sales (G3.1)."""

from typing import Any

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
    run_ddl,
    runs_in,
)

revision: str = "a5e6f7b8c9d0"
down_revision: str | None = "f4d5e6a7b8c9"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

CHANNELS = "'telegram', 'site', 'retail', 'api'"
STATUSES = "'paid', 'pending', 'refunded'"
GRANT_SEQUENCE = "GRANT USAGE, SELECT ON SEQUENCE %(sequence)s TO %(role)s"


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    """A check constraint named by the project's convention."""
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def moment(name: str, *, default_now: bool = False, nullable: bool = False) -> sa.Column[Any]:
    """A timestamp with a time zone."""
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=nullable,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create sales, their lines, their number sequence and company isolation."""
    op.create_table(
        "sales",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Text(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("request_hash", sa.Text(), nullable=True),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="paid", nullable=False),
        sa.Column("customer", sa.Text(), server_default="", nullable=False),
        sa.Column("bot_username", sa.Text(), nullable=True),
        sa.Column("manager", sa.Text(), nullable=True),
        sa.Column("total", sa.Numeric(14, 2), nullable=False),
        sa.Column("cost", sa.Numeric(14, 2), nullable=False),
        sa.Column("margin", sa.Numeric(14, 2), nullable=False),
        moment("occurred_at", default_now=True, nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales")),
        sa.UniqueConstraint("number", name=op.f("uq_sales_number")),
        sa.UniqueConstraint("org_id", "external_id", name=op.f("uq_sales_org_external")),
        sa.UniqueConstraint("org_id", "idempotency_key", name=op.f("uq_sales_org_idempotency")),
        check("sales", f"channel IN ({CHANNELS})", "channel_known"),
        check("sales", f"status IN ({STATUSES})", "status_known"),
        check("sales", "length(number) BETWEEN 1 AND 32", "number_length"),
        check("sales", "external_id IS NULL OR length(external_id) <= 120", "external_length"),
        check("sales", "idempotency_key IS NULL OR length(idempotency_key) <= 128", "key_length"),
        check("sales", "request_hash IS NULL OR length(request_hash) = 64", "hash_length"),
        check("sales", "length(customer) <= 200", "customer_length"),
        check("sales", "bot_username IS NULL OR length(bot_username) <= 64", "bot_length"),
        check("sales", "manager IS NULL OR length(manager) <= 120", "manager_length"),
        check("sales", "total >= 0 AND cost >= 0", "money_not_negative"),
    )
    op.create_index("ix_sales_org_time", "sales", ["org_id", "occurred_at", "id"])
    op.create_index("ix_sales_org_channel", "sales", ["org_id", "channel", "occurred_at"])
    op.create_table(
        "sale_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sale_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.Text(), server_default="", nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(14, 2), nullable=False),
        sa.Column("cost", sa.Numeric(14, 2), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sale_items")),
        sa.ForeignKeyConstraint(
            ["sale_id"], ["sales.id"], name=op.f("fk_sale_items_sale_id_sales"), ondelete="CASCADE"
        ),
        check("sale_items", "quantity BETWEEN 1 AND 9999", "quantity_range"),
        check("sale_items", "price >= 0 AND cost >= 0", "money_not_negative"),
        check("sale_items", "length(sku) <= 120", "sku_length"),
        check("sale_items", "length(name) BETWEEN 1 AND 300", "name_length"),
    )
    op.create_index("ix_sale_items_sale", "sale_items", ["sale_id"])
    op.create_index("ix_sale_items_org_sku", "sale_items", ["org_id", "sku"])
    for table in ("sales", "sale_items"):
        enable_company_isolation(table)
        grant_to_application(scope, table, APPLICATION_WRITES)
        grant_to_sweeper(table, ("SELECT",))
    op.execute(sa.text("CREATE SEQUENCE sales_number_seq START WITH 1 INCREMENT BY 1 NO CYCLE"))
    run_ddl(GRANT_SEQUENCE, sequence="sales_number_seq", role=scope.application_role)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the sales tables and their sequence."""
    op.execute(sa.text("DROP SEQUENCE sales_number_seq"))
    for table in ("sale_items", "sales"):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        disable_company_isolation(table)
    op.drop_table("sale_items")
    op.drop_table("sales")
