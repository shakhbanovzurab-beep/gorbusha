"""A sweeper-readable count of people for the ecosystem projection (ADR 0091).

The projection runs as the sweeper and may not read personal rows directly. This function
returns only three aggregate counts, so a dashboard never sees a person's data.
"""

from alembic import op

from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, open_function, runs_in

revision: str = "z3d4e5f6a7b8"
down_revision: str | None = "z2c3d4e5f6a7"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

FUNCTION = """
CREATE FUNCTION analytics_user_counts(start_at timestamptz, end_at timestamptz)
RETURNS TABLE(total bigint, new_people bigint, active_people bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT count(*),
           count(*) FILTER (WHERE created_at >= start_at AND created_at < end_at),
           count(*) FILTER (WHERE last_login_at >= start_at AND last_login_at < end_at)
    FROM users
$$
"""


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the aggregate function and let the projection's role run it."""
    del scope
    op.execute(FUNCTION)
    open_function("analytics_user_counts", ("timestamptz", "timestamptz"), (SWEEPER_ROLE,))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the aggregate function."""
    del scope
    op.execute("DROP FUNCTION IF EXISTS analytics_user_counts(timestamptz, timestamptz)")
