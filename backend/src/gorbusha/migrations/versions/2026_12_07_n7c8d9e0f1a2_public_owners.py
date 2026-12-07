"""Public owners of accounts, for the cross-tenant directories' avatars (2026-12-07).

A store directory lists accounts of other tenants, and row-level security hides their
memberships. The avatar is the account owner's uploaded profile photo, so the directories
need the owner's person id. This function returns ids only, never names, contacts or roles.
"""

from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    drop_function,
    open_function,
    runs_in,
)

revision: str = "n7c8d9e0f1a2"
down_revision: str | None = "m6b7c8d9e0f1"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

FUNCTION = """
CREATE FUNCTION workspaces_public_owners(targets uuid[])
RETURNS TABLE (org_id uuid, user_id uuid)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT DISTINCT ON (m.org_id) m.org_id, m.user_id
    FROM public.memberships AS m
    WHERE m.org_id = ANY(targets)
      AND m.is_owner
      AND m.state = 'active'
    ORDER BY m.org_id, m.joined_at, m.id
$$
"""


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the lookup and let the application execute it."""
    op.execute(FUNCTION)
    open_function("workspaces_public_owners", ("uuid[]",), (scope.application_role,))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the lookup."""
    del scope
    drop_function("workspaces_public_owners", ("uuid[]",))
