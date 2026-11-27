"""A public store directory for suppliers (owner's rule, 2026-11-26).

The supplier's stores screen lists every store of the platform, not only the stores that
ordered. Row-level security admits an account's own organization to its members, so the
list reads public account fields through a SECURITY DEFINER function, like
`workspaces_public_account`. Only the fields a counterpart may know leave the tenant.
"""

from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    drop_function,
    open_function,
    runs_in,
)

revision: str = "a8b9c0d1e2f3"
down_revision: str | None = "a5b6c7d8e9f0"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

FUNCTION = """
CREATE FUNCTION workspaces_public_stores()
RETURNS TABLE (
    account_id uuid,
    status text,
    name text,
    city text,
    phone text,
    profile text,
    registered_at timestamptz
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT o.id, o.status, o.name, o.city, o.phone,
           COALESCE(p.profile, ''), o.created_at
    FROM public.organizations AS o
    LEFT JOIN public.store_profiles AS p ON p.org_id = o.id
    WHERE o.kind = 'store' AND o.state = 'active'
$$
"""


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the public store lookup and let the application execute it."""
    op.execute(FUNCTION)
    open_function("workspaces_public_stores", (), (scope.application_role,))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the lookup."""
    del scope
    drop_function("workspaces_public_stores", ())
