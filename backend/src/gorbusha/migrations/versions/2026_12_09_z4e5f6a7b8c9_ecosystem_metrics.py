"""One aggregate function for the ecosystem projection (ADR 0091).

The projector runs as the sweeper and must not read personal rows. This function returns
only aggregate numbers: sales, people, storage and Leo spend. The old user-count helper is
replaced by this single call.
"""

from alembic import op

from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, open_function, runs_in

revision: str = "z4e5f6a7b8c9"
down_revision: str | None = "z3d4e5f6a7b8"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

FUNCTION = """
CREATE FUNCTION analytics_ecosystem_metrics(
    start_at timestamptz, end_at timestamptz, storage_limit bigint
)
RETURNS TABLE(
    sales bigint, sales_revenue numeric, sales_profit numeric,
    refunds bigint, refund_amount numeric,
    users_total bigint, users_new bigint, users_active bigint,
    storage_used bigint, storage_files bigint,
    storage_over_80 bigint, storage_over_90 bigint, storage_over_100 bigint,
    leo_requests bigint, leo_failed bigint, leo_active_users bigint,
    leo_cost_usd numeric, leo_cost_rub numeric,
    leo_input_tokens bigint, leo_output_tokens bigint, leo_cached_tokens bigint,
    leo_audio_tokens bigint, leo_image_tokens bigint
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    WITH paid AS (
        SELECT count(*) AS sales,
               coalesce(sum(total), 0) AS revenue,
               coalesce(sum(margin), 0) AS profit
        FROM sales
        WHERE status = 'paid' AND occurred_at >= start_at AND occurred_at < end_at
    ),
    refunded AS (
        SELECT count(*) AS refunds, coalesce(sum(total), 0) AS amount
        FROM sales
        WHERE status = 'refunded' AND occurred_at >= start_at AND occurred_at < end_at
    ),
    people AS (
        SELECT count(*) AS total,
               count(*) FILTER (WHERE created_at >= start_at AND created_at < end_at) AS new_people,
               count(*) FILTER (
                   WHERE last_login_at >= start_at AND last_login_at < end_at
               ) AS active_people
        FROM users
    ),
    usage AS (
        SELECT coalesce(sum(used_bytes), 0) AS used,
               count(*) FILTER (WHERE used_bytes > storage_limit * 0.8) AS over_80,
               count(*) FILTER (WHERE used_bytes > storage_limit * 0.9) AS over_90,
               count(*) FILTER (WHERE used_bytes >= storage_limit) AS over_100
        FROM storage_usage
    ),
    files AS (
        SELECT count(*) AS total FROM storage_files WHERE deleted_at IS NULL
    ),
    leo AS (
        SELECT count(*) AS requests,
               count(*) FILTER (WHERE outcome = 'failed') AS failed,
               count(DISTINCT user_id) AS active_users,
               coalesce(sum(cost_usd), 0) AS cost_usd,
               sum(cost_rub) AS cost_rub,
               coalesce(sum(input_tokens), 0) AS input_tokens,
               coalesce(sum(output_tokens), 0) AS output_tokens,
               coalesce(sum(cached_tokens), 0) AS cached_tokens,
               coalesce(sum(input_audio_tokens + output_audio_tokens), 0) AS audio_tokens,
               coalesce(sum(input_image_tokens + output_image_tokens), 0) AS image_tokens
        FROM provider_costs
        WHERE feature LIKE 'agent.%' AND created_at >= start_at AND created_at < end_at
    )
    SELECT paid.sales, paid.revenue, paid.profit,
           refunded.refunds, refunded.amount,
           people.total, people.new_people, people.active_people,
           usage.used, files.total, usage.over_80, usage.over_90, usage.over_100,
           leo.requests, leo.failed, leo.active_users,
           leo.cost_usd, leo.cost_rub,
           leo.input_tokens, leo.output_tokens, leo.cached_tokens,
           leo.audio_tokens, leo.image_tokens
    FROM paid, refunded, people, usage, files, leo
$$
"""


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the aggregate function, grant it to the projection, drop the old count helper."""
    del scope
    op.execute(FUNCTION)
    open_function(
        "analytics_ecosystem_metrics",
        ("timestamptz", "timestamptz", "bigint"),
        (SWEEPER_ROLE,),
    )
    op.execute("DROP FUNCTION if EXISTS analytics_user_counts(timestamptz, timestamptz)")


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the aggregate function."""
    del scope
    op.execute("DROP FUNCTION analytics_ecosystem_metrics(timestamptz, timestamptz, bigint)")
