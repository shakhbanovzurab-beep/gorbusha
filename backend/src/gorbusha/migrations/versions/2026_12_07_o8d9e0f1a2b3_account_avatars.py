"""The account's own avatar and the keys the cross-tenant lists may read (2026-12-07).

Avatars used to live on the person; an account with several members had no single image.
The key moves to the account. The existing photo of the account's first owner is copied so
no uploaded image disappears. The public key lookup returns only account ids and storage
keys; the application signs the links itself.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    drop_function,
    open_function,
    runs_in,
)

revision: str = "o8d9e0f1a2b3"
down_revision: str | None = "n7c8d9e0f1a2"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

BACKFILL = """
UPDATE public.organizations AS o
SET avatar_key = candidate.avatar_key
FROM (
    SELECT DISTINCT ON (m.org_id) m.org_id, u.avatar_key
    FROM public.memberships AS m
    JOIN public.users AS u ON u.id = m.user_id
    WHERE m.state = 'active' AND u.avatar_key IS NOT NULL
    ORDER BY m.org_id, m.is_owner DESC, m.joined_at, m.id
) AS candidate
WHERE o.id = candidate.org_id AND o.avatar_key IS NULL
"""

FUNCTION = """
CREATE FUNCTION workspaces_public_avatar_keys(targets uuid[])
RETURNS TABLE (org_id uuid, avatar_key text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT o.id, o.avatar_key
    FROM public.organizations AS o
    WHERE o.id = ANY(targets) AND o.avatar_key IS NOT NULL
$$
"""


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the account avatar, copy the uploaded owner photos and expose the keys."""
    op.add_column("organizations", sa.Column("avatar_key", sa.Text(), nullable=True))
    op.execute(BACKFILL)
    op.execute(FUNCTION)
    open_function("workspaces_public_avatar_keys", ("uuid[]",), (scope.application_role,))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the lookup and the account avatar."""
    del scope
    drop_function("workspaces_public_avatar_keys", ("uuid[]",))
    op.drop_column("organizations", "avatar_key")
