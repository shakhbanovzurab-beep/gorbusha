"""Account-named aliases of the tenancy functions (G0.3).

The storage still names the company column `org_id`; the new account policy and the new
slices read through `app_account_id()` and `app_member_account_ids()`. The wrappers keep
the old policies working during the bridge and disappear with the physical rename.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    drop_function,
    open_function,
    runs_in,
)

revision: str = "36cfe98ef6c5"
down_revision: str | None = "75770314af45"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the account-named wrappers and open them to the application and sweeper."""
    op.execute(
        sa.text(
            "CREATE FUNCTION app_account_id() RETURNS uuid "
            "LANGUAGE sql STABLE PARALLEL SAFE AS $$ SELECT public.app_org_id() $$"
        )
    )
    op.execute(
        sa.text(
            "CREATE FUNCTION app_member_account_ids() RETURNS uuid[] "
            "LANGUAGE sql STABLE AS $$ SELECT public.app_member_org_ids() $$"
        )
    )
    open_function("app_account_id", (), (scope.application_role, SWEEPER_ROLE))
    open_function("app_member_account_ids", (), (scope.application_role, SWEEPER_ROLE))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the wrappers."""
    del scope
    drop_function("app_member_account_ids", ())
    drop_function("app_account_id", ())
