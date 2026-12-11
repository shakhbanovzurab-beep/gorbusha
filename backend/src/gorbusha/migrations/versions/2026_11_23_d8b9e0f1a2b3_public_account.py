"""A public account by id for starting a conversation (G4.6).

Row-level security admits an account's own organization to its members and nobody else's.
A store that wants to write to a supplier needs that supplier's name first, so this
function reads the public fields of one account as the table's owner. It returns ids and
common account fields only, never members, profiles' details or credentials.
"""

from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope, drop_function, open_function

revision: str = "d8b9e0f1a2b3"
down_revision: str | None = "c7a8d9e0f1a2"
branch_labels: str | None = None
depends_on: str | None = None

FUNCTION = """
CREATE FUNCTION workspaces_public_account(target uuid)
RETURNS TABLE (account_id uuid, kind text, status text, name text, phone text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT o.id, o.kind, o.status, o.name, o.phone
    FROM public.organizations AS o
    WHERE o.id = target
$$
"""


def upgrade(scope: MigrationScope) -> None:
    """Create the lookup and let the application execute it."""
    op.execute(FUNCTION)
    open_function("workspaces_public_account", ("uuid",), (scope.application_role,))


def downgrade(scope: MigrationScope) -> None:
    """Drop the lookup."""
    del scope
    drop_function("workspaces_public_account", ("uuid",))
