"""A registered company's INN: the registration asks every home before it starts (G11.2).

The account tables are isolated by row-level security, so the application cannot see another
tenant's company. This function is the one narrow read: it answers whether any account of
the home already holds the INN, and nothing else.
"""

from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    drop_function,
    open_function,
    runs_in,
)

revision: str = "c7d8e9f0a1b2"
down_revision: str | tuple[str, str] | None = "f1a2b3c4d5e6"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

FUNCTION = "registered_company_inn"
CREATE = """
CREATE FUNCTION registered_company_inn(candidate text)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
    SELECT EXISTS (
        SELECT 1 FROM organizations WHERE inn = candidate AND inn <> ''
    )
$$
"""


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the read-only check and open it to the application role."""
    op.execute(CREATE)
    open_function(FUNCTION, ("text",), (scope.application_role,))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the check."""
    del scope
    drop_function(FUNCTION, ("text",))
