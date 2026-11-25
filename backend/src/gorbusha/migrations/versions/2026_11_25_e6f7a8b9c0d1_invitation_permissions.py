"""An invitation can carry the rights its person joins with (owner's decision, 2026-11-25).

The head sets the position and the rights while inviting; the accepted membership gets
exactly them. `NULL` means "by the job title", as before.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "e6f7a8b9c0d1"
down_revision: str | tuple[str, str] | None = "d5e6f7a8b9c0"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

KNOWN = "ARRAY['cabinet', 'prices', 'orders', 'billing', 'team']::text[]"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the rights an invitation promises."""
    del scope
    op.add_column(
        "invitations",
        sa.Column("permissions", postgresql.ARRAY(sa.Text()), nullable=True),
    )
    op.create_check_constraint(
        op.f("ck_invitations_permissions_known"),
        "invitations",
        f"permissions IS NULL OR permissions <@ {KNOWN}",
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Undo: an invitation names only the job title again."""
    del scope
    op.drop_constraint(op.f("ck_invitations_permissions_known"), "invitations", type_="check")
    op.drop_column("invitations", "permissions")
