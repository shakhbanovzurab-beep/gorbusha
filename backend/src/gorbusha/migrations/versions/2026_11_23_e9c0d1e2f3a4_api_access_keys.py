"""API keys, request logs, webhook endpoints and Telegram connections (G5.1).

Every row belongs to an account and is company-isolated. `api_keys` keeps a lookup prefix
and the SHA-256 of the secret, never the secret. Request logs are monthly partitions kept
for four months. A SECURITY DEFINER function finds a key by its prefix before any account
scope exists; it returns the fields authentication needs and nothing personal.
"""

from datetime import datetime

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
    open_function,
    revoke_from_application,
    revoke_from_sweeper,
    runs_in,
)
from gorbusha.core.db.partitions.policy import (
    MonthlyPartitions,
    monthly_partition_range,
    register_monthly_partitions,
    unregister_monthly_partitions,
)

revision: str = "e9c0d1e2f3a4"
down_revision: str | None = "d8b9e0f1a2b3"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

STATUSES = "'active', 'revoked', 'expired'"
ENVIRONMENTS = "'live', 'test'"
DELIVERY_STATES = "'pending', 'delivered', 'failed'"
TELEGRAM_STATES = "'active', 'paused', 'disconnected'"
TELEGRAM_MODES = "'webhook', 'polling'"
TABLES = (
    "api_keys",
    "webhook_endpoints",
    "webhook_deliveries",
    "telegram_connections",
)
LOGS = MonthlyPartitions("api_request_logs", ahead_months=2, keep_months=4)
KEY_FUNCTION = """
CREATE FUNCTION api_access_key_by_prefix(target text)
RETURNS TABLE (
    key_id uuid, account_id uuid, secret_hash text, environment text, scopes text[],
    status text, expires_at timestamptz, rate_limit_per_minute integer,
    last_used_at timestamptz, request_count bigint, created_by uuid
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT k.id, k.account_id, k.secret_hash, k.environment, k.scopes, k.status,
           k.expires_at, k.rate_limit_per_minute, k.last_used_at, k.request_count,
           k.created_by
    FROM public.api_keys AS k
    WHERE k.prefix = target
$$
"""


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def moment(name: str, *, default_now: bool = False, nullable: bool = False) -> sa.Column[datetime]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=nullable,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the tables, the key lookup and the partition window."""
    _keys()
    _logs()
    _webhooks()
    _telegram()
    for table in TABLES:
        enable_company_isolation(table, column="account_id")
        grant_to_application(scope, table, APPLICATION_WRITES)
        grant_to_sweeper(table, ("SELECT",))
    enable_company_isolation("api_request_logs", column="account_id")
    grant_to_application(scope, "api_request_logs", ("SELECT", "INSERT"))
    grant_to_sweeper("api_request_logs", ("SELECT",))
    register_monthly_partitions(LOGS)
    op.execute(KEY_FUNCTION)
    open_function("api_access_key_by_prefix", ("text",), (scope.application_role,))


def _keys() -> None:
    op.create_table(
        "api_keys",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("prefix", sa.Text(), nullable=False),
        sa.Column("secret_hash", sa.Text(), nullable=False),
        sa.Column("environment", sa.Text(), server_default="live", nullable=False),
        sa.Column(
            "scopes", sa.ARRAY(sa.Text()), server_default=sa.text("'{}'::text[]"), nullable=False
        ),
        sa.Column("status", sa.Text(), server_default="active", nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("last_used_at", nullable=True),
        moment("expires_at", nullable=True),
        sa.Column(
            "rate_limit_per_minute", sa.Integer(), server_default=sa.text("60"), nullable=False
        ),
        sa.Column("request_count", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_api_keys")),
        check("api_keys", f"status IN ({STATUSES})", "status_known"),
        check("api_keys", f"environment IN ({ENVIRONMENTS})", "environment_known"),
        check("api_keys", "length(name) BETWEEN 1 AND 120", "name_length"),
        check("api_keys", "length(prefix) BETWEEN 1 AND 64", "prefix_length"),
        check("api_keys", "length(secret_hash) = 64", "hash_length"),
        check("api_keys", "rate_limit_per_minute > 0", "rate_positive"),
        check("api_keys", "request_count >= 0", "count_not_negative"),
        sa.UniqueConstraint("prefix", name=op.f("uq_api_keys_prefix")),
    )
    op.create_index("ix_api_keys_account_status", "api_keys", ["account_id", "status"])


def _logs() -> None:
    op.create_table(
        "api_request_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("key_id", sa.Uuid(), nullable=True),
        sa.Column("key_name", sa.Text(), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("status", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.Column("ip", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", "at", name=op.f("pk_api_request_logs")),
        check("api_request_logs", "duration_ms >= 0", "duration_not_negative"),
        check("api_request_logs", "status BETWEEN 100 AND 599", "status_range"),
        postgresql_partition_by=monthly_partition_range("at"),
    )
    op.create_index("ix_api_request_logs_account_time", "api_request_logs", ["account_id", "at"])
    op.create_index("ix_api_request_logs_key_time", "api_request_logs", ["key_id", "at"])


def _webhooks() -> None:
    op.create_table(
        "webhook_endpoints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "events", sa.ARRAY(sa.Text()), server_default=sa.text("'{}'::text[]"), nullable=False
        ),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("secret_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("secret_prefix", sa.Text(), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("last_delivery_at", nullable=True),
        sa.Column("failure_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_webhook_endpoints")),
        check("webhook_endpoints", "length(url) BETWEEN 1 AND 2048", "url_length"),
        check("webhook_endpoints", "length(description) <= 300", "description_length"),
        check("webhook_endpoints", "length(secret_prefix) <= 64", "secret_prefix_length"),
        check("webhook_endpoints", "failure_count >= 0", "failure_not_negative"),
    )
    op.create_index("ix_webhook_endpoints_account", "webhook_endpoints", ["account_id"])
    op.create_table(
        "webhook_deliveries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("endpoint_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=True),
        sa.Column("event", sa.Text(), nullable=False),
        moment("at", default_now=True, nullable=False),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        moment("next_attempt_at", nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_webhook_deliveries")),
        sa.ForeignKeyConstraint(
            ["endpoint_id"],
            ["webhook_endpoints.id"],
            name=op.f("fk_webhook_deliveries_endpoint_id_webhook_endpoints"),
            ondelete="CASCADE",
        ),
        check("webhook_deliveries", f"status IN ({DELIVERY_STATES})", "status_known"),
        check("webhook_deliveries", "attempts BETWEEN 0 AND 10", "attempts_range"),
        check(
            "webhook_deliveries",
            "response_status IS NULL OR response_status BETWEEN 100 AND 599",
            "response_status_range",
        ),
        check("webhook_deliveries", "duration_ms >= 0", "duration_not_negative"),
        sa.UniqueConstraint("endpoint_id", "event_id", name=op.f("uq_webhook_deliveries_event")),
    )
    op.create_index(
        "ix_webhook_deliveries_account_time", "webhook_deliveries", ["account_id", "at"]
    )
    op.create_index(
        "ix_webhook_deliveries_due",
        "webhook_deliveries",
        ["next_attempt_at"],
        postgresql_where=sa.text("status = 'pending'"),
    )


def _telegram() -> None:
    op.create_table(
        "telegram_connections",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), server_default="disconnected", nullable=False),
        sa.Column("bot_username", sa.Text(), nullable=True),
        sa.Column("token_ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("token_prefix", sa.Text(), nullable=True),
        sa.Column("webhook_secret_ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("webhook_secret_prefix", sa.Text(), nullable=True),
        sa.Column("chat_id", sa.Text(), nullable=True),
        sa.Column(
            "events", sa.ARRAY(sa.Text()), server_default=sa.text("'{}'::text[]"), nullable=False
        ),
        sa.Column("mode", sa.Text(), server_default="webhook", nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        moment("last_update_at", nullable=True),
        sa.Column("last_update_id", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("account_id", name=op.f("pk_telegram_connections")),
        check("telegram_connections", f"status IN ({TELEGRAM_STATES})", "status_known"),
        check("telegram_connections", f"mode IN ({TELEGRAM_MODES})", "mode_known"),
        check("telegram_connections", "length(bot_username) <= 64", "username_length"),
        check("telegram_connections", "length(token_prefix) <= 64", "token_prefix_length"),
        check(
            "telegram_connections", "length(webhook_secret_prefix) <= 64", "secret_prefix_length"
        ),
        check("telegram_connections", "length(chat_id) <= 64", "chat_length"),
        check("telegram_connections", "last_update_id >= 0", "update_not_negative"),
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the lookup and the tables."""
    unregister_monthly_partitions(LOGS.table)
    op.execute("DROP FUNCTION api_access_key_by_prefix(text)")
    for table in reversed(TABLES):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        disable_company_isolation(table)
    revoke_from_sweeper("api_request_logs")
    revoke_from_application(scope, "api_request_logs")
    disable_company_isolation("api_request_logs")
    op.drop_table("telegram_connections")
    op.drop_table("webhook_deliveries")
    op.drop_table("webhook_endpoints")
    op.drop_table("api_request_logs")
    op.drop_table("api_keys")
