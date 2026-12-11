"""Allow the catalogue's `price_list` upload purpose (G1.2)."""

from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "ab12cd34ef56"
down_revision: str | None = "dd14a3e83ed7"
branch_labels: str | None = None
depends_on: str | None = None

OLD_PURPOSES = (
    "'file_manager', 'recording', 'leo_attachment', 'ticket_attachment', 'workspace_upload', "
    "'app_build', 'task_attachment'"
)
PURPOSES = f"{OLD_PURPOSES}, 'price_list'"


def upgrade(scope: MigrationScope) -> None:
    """Let an upload carry the purpose the catalogue claims."""
    del scope
    op.drop_constraint(op.f("ck_uploads_purpose_known"), "uploads", type_="check")
    op.create_check_constraint(
        op.f("ck_uploads_purpose_known"), "uploads", f"purpose IN ({PURPOSES})"
    )


def downgrade(scope: MigrationScope) -> None:
    """Return the purposes to the set before the catalogue's upload."""
    del scope
    op.drop_constraint(op.f("ck_uploads_purpose_known"), "uploads", type_="check")
    op.create_check_constraint(
        op.f("ck_uploads_purpose_known"), "uploads", f"purpose IN ({OLD_PURPOSES})"
    )
