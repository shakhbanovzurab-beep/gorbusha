"""The store's public Telegram handle and fuller public directory (2026-12-08)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    drop_function,
    open_function,
    runs_in,
)

revision: str = "v6e7f8a9b0c1"
down_revision: str | None = "u5d6e7f8a9b0"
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
    address text,
    contact_name text,
    telegram_username text,
    registered_at timestamptz
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT o.id, o.status, o.name, o.city, o.phone,
           COALESCE(p.profile, ''), o.address, o.contact_name,
           COALESCE(p.telegram_username, ''), o.created_at
    FROM public.organizations AS o
    LEFT JOIN public.store_profiles AS p ON p.org_id = o.id
    WHERE o.kind = 'store' AND o.state = 'active'
$$
"""

FORMER = """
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
    """Store the handle and expose the fuller public store card."""
    op.add_column(
        "store_profiles",
        sa.Column("telegram_username", sa.Text(), server_default="", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_store_profiles_telegram_length"),
        "store_profiles",
        "length(telegram_username) <= 64",
    )
    drop_function("workspaces_public_stores", ())
    op.execute(FUNCTION)
    open_function("workspaces_public_stores", (), (scope.application_role,))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Return the older public store card and forget the handle."""
    drop_function("workspaces_public_stores", ())
    op.execute(FORMER)
    open_function("workspaces_public_stores", (), (scope.application_role,))
    op.drop_constraint(op.f("ck_store_profiles_telegram_length"), "store_profiles", type_="check")
    op.drop_column("store_profiles", "telegram_username")
