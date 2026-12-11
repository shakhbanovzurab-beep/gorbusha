"""A member's rights can be edited beyond their job title (owner's decision, 2026-11-25).

The job title still sets the defaults; the head may give a person an explicit set instead.
`NULL` means "by the job title", so nothing changes for existing members.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "d5e6f7a8b9c0"
down_revision: str | tuple[str, str] | None = "c4d5e6f7a8b9"
branch_labels: str | None = None
depends_on: str | None = None

KNOWN = "ARRAY['cabinet', 'prices', 'orders', 'billing', 'team']::text[]"


def upgrade(scope: MigrationScope) -> None:
    """Add the explicit rights of a member, empty by default."""
    del scope
    op.add_column(
        "memberships",
        sa.Column("permissions", postgresql.ARRAY(sa.Text()), nullable=True),
    )
    op.create_check_constraint(
        op.f("ck_memberships_permissions_known"),
        "memberships",
        f"permissions IS NULL OR permissions <@ {KNOWN}",
    )


def downgrade(scope: MigrationScope) -> None:
    """Undo: every member follows their job title again."""
    del scope
    op.drop_constraint(op.f("ck_memberships_permissions_known"), "memberships", type_="check")
    op.drop_column("memberships", "permissions")
