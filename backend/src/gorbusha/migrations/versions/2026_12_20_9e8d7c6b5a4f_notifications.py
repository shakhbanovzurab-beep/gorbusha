"""Push subscriptions, notification switches and the durable delivery queue.

The three tables are personal: row-level security admits a person's own rows. The
application role gets a second policy guarded by `app_operator()` for the operator's
broadcast, and the sweep role reads and leases deliveries. Subscription credentials are
sealed by the slice; the endpoint digest is the only ownership key kept in clear.
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    MigrationScope,
    disable_user_isolation,
    drop_function,
    enable_user_isolation,
    grant_to_application,
    grant_to_sweeper,
    open_function,
    revoke_from_application,
    revoke_from_sweeper,
    run_ddl,
)

revision: str = "9e8d7c6b5a4f"
down_revision: str | None = "f7e6d5c4b3a2"
branch_labels: str | None = None
depends_on: str | None = None

TABLES = ("push_subscriptions", "notification_preferences", "push_deliveries")
OPERATOR_POLICY = "notifications_operator_access"
CREATE_OPERATOR_POLICY = (
    "CREATE POLICY %(policy)s ON %(table)s TO %(role)s "
    "USING (app_operator()) WITH CHECK (app_operator())"
)
DROP_POLICY = "DROP POLICY %(policy)s ON %(table)s"
CLAIM_FUNCTION = """
CREATE FUNCTION claim_push_endpoint(target text) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
  DELETE FROM public.push_subscriptions
  WHERE endpoint_hash = target
    AND user_id IS DISTINCT FROM public.app_user_id()
$$
"""
CATEGORIES = "'messages', 'orders', 'support', 'announcements'"
STATUSES = "'queued', 'sending', 'sent', 'failed', 'expired'"
REASONS = "'gone', 'invalid', 'disabled'"
CODE = "~ '^[a-z0-9_.:-]{1,64}$'"


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def moment(name: str, *, default_now: bool = False, nullable: bool = False) -> sa.Column[datetime]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=nullable,
    )


def upgrade(scope: MigrationScope) -> None:
    """Create the push tables, RLS policies, grants and the endpoint claim function."""
    _subscriptions()
    _preferences()
    _deliveries()
    op.execute(sa.text(CLAIM_FUNCTION))
    open_function("claim_push_endpoint", ("text",), (scope.application_role,))
    for table in TABLES:
        enable_user_isolation(table)
        run_ddl(
            CREATE_OPERATOR_POLICY,
            table=table,
            policy=OPERATOR_POLICY,
            role=scope.application_role,
        )
        grant_to_application(scope, table, APPLICATION_WRITES)
    grant_to_sweeper("push_deliveries", ("SELECT", "UPDATE", "DELETE"))
    grant_to_sweeper("push_subscriptions", ("SELECT", "DELETE"))


def downgrade(scope: MigrationScope) -> None:
    """Drop the policies, grants, tables and the endpoint claim function."""
    revoke_from_sweeper("push_subscriptions")
    revoke_from_sweeper("push_deliveries")
    drop_function("claim_push_endpoint", ("text",))
    for table in reversed(TABLES):
        revoke_from_application(scope, table)
        run_ddl(DROP_POLICY, table=table, policy=OPERATOR_POLICY)
        disable_user_isolation(table)
        op.drop_table(table)


def _subscriptions() -> None:
    table = "push_subscriptions"
    op.create_table(
        table,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("endpoint_hash", sa.Text(), nullable=False),
        sa.Column("endpoint_host", sa.Text(), nullable=False),
        sa.Column("device_name", sa.Text(), server_default="", nullable=False),
        sa.Column("secret_sealed", sa.LargeBinary(), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        moment("last_success_at", nullable=True),
        moment("last_failure_at", nullable=True),
        sa.Column("failure_count", sa.Integer(), server_default="0", nullable=False),
        moment("disabled_at", nullable=True),
        sa.Column("disabled_reason", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.UniqueConstraint("endpoint_hash", name=op.f(f"uq_{table}_endpoint_hash")),
        check(table, "char_length(endpoint_hash) = 64", "endpoint_hash_length"),
        check(table, "char_length(endpoint_host) BETWEEN 1 AND 255", "endpoint_host_length"),
        check(table, "char_length(device_name) <= 80", "device_name_length"),
        check(table, "octet_length(secret_sealed) > 0", "secret_present"),
        check(table, "failure_count >= 0", "failure_count_non_negative"),
        check(table, f"disabled_reason IS NULL OR disabled_reason IN ({REASONS})", "reason_known"),
        check(table, "(disabled_at IS NULL) = (disabled_reason IS NULL)", "reason_matches"),
    )
    op.create_index(f"ix_{table}_user", table, ["user_id", "created_at"])


def _preferences() -> None:
    table = "notification_preferences"
    op.create_table(
        table,
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("messages", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("orders", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("support", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("announcements", sa.Boolean(), server_default=sa.true(), nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("user_id", name=op.f(f"pk_{table}")),
    )


def _deliveries() -> None:
    table = "push_deliveries"
    op.create_table(
        table,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("tag", sa.Text(), server_default="", nullable=False),
        sa.Column("dedupe_key", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="queued", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        moment("run_at", default_now=True, nullable=False),
        moment("sending_until", nullable=True),
        sa.Column("last_status", sa.Integer(), nullable=True),
        sa.Column("last_error_code", sa.Text(), nullable=True),
        moment("created_at", default_now=True, nullable=False),
        moment("finished_at", nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(
            ["subscription_id"],
            ["push_subscriptions.id"],
            name=op.f("fk_push_deliveries_subscription_id_push_subscriptions"),
            ondelete="CASCADE",
        ),
        check(table, f"category IN ({CATEGORIES})", "category_known"),
        check(table, f"status IN ({STATUSES})", "status_known"),
        check(table, "length(title) BETWEEN 1 AND 80", "title_length"),
        check(table, "length(body) BETWEEN 1 AND 500", "body_length"),
        check(table, "length(url) BETWEEN 1 AND 512", "url_length"),
        check(table, "length(tag) <= 128", "tag_length"),
        check(table, "dedupe_key IS NULL OR length(dedupe_key) BETWEEN 1 AND 128", "dedupe_length"),
        check(table, "attempts >= 0", "attempts_not_negative"),
        check(table, f"last_error_code IS NULL OR last_error_code {CODE}", "error_code_form"),
        check(
            table,
            "(status IN ('sent', 'failed', 'expired')) = (finished_at IS NOT NULL)",
            "finished",
        ),
        check(table, "(status = 'sending') = (sending_until IS NOT NULL)", "sending_leased"),
    )
    op.create_index(
        f"ix_{table}_due",
        table,
        ["run_at", "id"],
        postgresql_where=sa.text("status IN ('queued', 'sending')"),
    )
    op.create_index(f"ix_{table}_user", table, ["user_id", "created_at"])
    op.create_index(
        f"uq_{table}_dedupe",
        table,
        ["subscription_id", "dedupe_key"],
        unique=True,
        postgresql_where=sa.text("dedupe_key IS NOT NULL"),
    )
