"""The three dashboards' derived rows and the order's purchase price (G6.1).

Account rows are rebuilt daily from orders, the catalogue and sales and carry company
isolation. The ecosystem row holds no account id and lives in the EU home where the
operator reads it. `analytics_projection_state` carries pending days, the last rebuild and
any drift; it holds no personal data.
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
    runs_in,
)
from gorbusha.core.kernel.homes import Home

revision: str = "c5d6e7f8a9b0"
down_revision: str | None = "b3c4d5e6f7a8"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

STATUSES = "'sent', 'processing', 'packed', 'shipped', 'delivered', 'cancelled'"


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    """A check constraint named by the project's convention."""
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def moment(name: str, *, default_now: bool = False) -> sa.Column[Any]:
    """A timestamp with a time zone."""
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=False,
    )


def money(name: str) -> sa.Column[Any]:
    return sa.Column(name, sa.Numeric(16, 2), server_default="0", nullable=False)


def counter(name: str) -> sa.Column[Any]:
    return sa.Column(name, sa.Integer(), server_default="0", nullable=False)


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the projection tables and record the order's purchase price."""
    op.add_column(
        "order_items",
        sa.Column("cost", sa.Numeric(14, 2), server_default="0", nullable=False),
    )
    op.create_check_constraint(op.f("ck_order_items_cost_not_negative"), "order_items", "cost >= 0")
    _account_daily()
    _funnel()
    _catalog_health()
    _projection_state()
    for table in ("supplier_profiles", "store_profiles"):
        grant_to_sweeper(table, ("SELECT",))
    for table in ("analytics_account_daily", "analytics_order_funnel", "analytics_catalog_health"):
        enable_company_isolation(table, "account_id")
        grant_to_application(scope, table, APPLICATION_WRITES)
        grant_to_sweeper(table, APPLICATION_WRITES)
    grant_to_application(scope, "analytics_projection_state", APPLICATION_WRITES)
    grant_to_sweeper("analytics_projection_state", APPLICATION_WRITES)
    if scope.home is Home.EU:
        _ecosystem_daily()
        grant_to_application(scope, "analytics_ecosystem_daily", APPLICATION_WRITES)
        grant_to_sweeper("analytics_ecosystem_daily", APPLICATION_WRITES)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the projection tables and the order's cost column."""
    for table in ("supplier_profiles", "store_profiles"):
        revoke_from_sweeper(table)
    if scope.home is Home.EU:
        revoke_from_sweeper("analytics_ecosystem_daily")
        revoke_from_application(scope, "analytics_ecosystem_daily")
        op.drop_table("analytics_ecosystem_daily")
    revoke_from_sweeper("analytics_projection_state")
    revoke_from_application(scope, "analytics_projection_state")
    op.drop_table("analytics_projection_state")
    for table in ("analytics_catalog_health", "analytics_order_funnel", "analytics_account_daily"):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        disable_company_isolation(table)
        op.drop_table(table)
    op.drop_constraint(op.f("ck_order_items_cost_not_negative"), "order_items", type_="check")
    op.drop_column("order_items", "cost")


def _account_daily() -> None:
    table = "analytics_account_daily"
    op.create_table(
        table,
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        counter("orders"),
        counter("draft_orders"),
        money("revenue"),
        money("purchases"),
        money("average_order"),
        money("margin"),
        counter("catalog_products"),
        counter("out_of_stock"),
        sa.Column("fresh_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status_counts", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("top_stores", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("top_categories", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("top_products", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("top_suppliers", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("recent_orders", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column(
            "catalog_categories", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("account_id", "day", name=op.f(f"pk_{table}")),
        check(table, "orders >= 0 AND draft_orders >= 0", "counts_not_negative"),
        check(table, "catalog_products >= 0 AND out_of_stock >= 0", "catalog_not_negative"),
        check(table, "revenue >= 0 AND purchases >= 0 AND margin >= 0", "money_not_negative"),
    )
    op.create_index("ix_analytics_account_daily_day", table, ["day"])


def _funnel() -> None:
    table = "analytics_order_funnel"
    op.create_table(
        table,
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        counter("count"),
        money("amount"),
        sa.PrimaryKeyConstraint("account_id", "day", "status", name=op.f(f"pk_{table}")),
        check(table, f"status IN ({STATUSES})", "status_known"),
        check(table, "count >= 0", "count_not_negative"),
        check(table, "amount >= 0", "amount_not_negative"),
    )


def _catalog_health() -> None:
    table = "analytics_catalog_health"
    op.create_table(
        table,
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        counter("products"),
        counter("in_stock"),
        counter("out_of_stock"),
        counter("no_stock"),
        sa.Column("last_import_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("account_id", "day", name=op.f(f"pk_{table}")),
        check(
            table,
            "products >= 0 AND in_stock >= 0 AND out_of_stock >= 0 AND no_stock >= 0",
            "counts_not_negative",
        ),
    )


def _projection_state() -> None:
    table = "analytics_projection_state"
    op.create_table(
        table,
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("cursor", sa.Text(), nullable=True),
        sa.Column("state", sa.Text(), server_default="ok", nullable=False),
        sa.Column("detail", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("name", name=op.f(f"pk_{table}")),
    )


def _ecosystem_daily() -> None:
    table = "analytics_ecosystem_daily"
    op.create_table(
        table,
        sa.Column("day", sa.Date(), nullable=False),
        counter("stores"),
        counter("suppliers"),
        counter("orders"),
        counter("units"),
        money("amount"),
        counter("catalog_products"),
        counter("out_of_stock"),
        counter("attention"),
        counter("new_stores"),
        counter("active_stores"),
        counter("paused_stores"),
        counter("pending_stores"),
        counter("verified_suppliers"),
        counter("in_stock"),
        counter("no_stock"),
        money("average_price"),
        sa.Column("categories", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("status_rows", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("store_rows", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("supplier_rows", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("recent", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("attention_detail", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("day", name=op.f(f"pk_{table}")),
        check(table, "orders >= 0 AND stores >= 0 AND suppliers >= 0", "counts_not_negative"),
        check(table, "amount >= 0 AND average_price >= 0", "money_not_negative"),
    )
