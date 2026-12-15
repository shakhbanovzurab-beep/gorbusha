"""Folders nest and carry an icon and a colour.

ADR 0100. A folder keeps the server's hierarchy separator and its parent, so the cabinet can
show and create subfolders; its icon and colour are the platform's own and never reach the
mail server.
"""

from typing import Final

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "ce3a235c9e96"
down_revision: str | None = "3f7dc5fd58bc"
branch_labels: str | None = None
depends_on: str | None = None

TABLE: Final = "mail_folders"
COLORS: Final = "'gray', 'red', 'orange', 'yellow', 'green', 'teal', 'blue', 'violet', 'pink'"
ICONS: Final = (
    "'folder', 'briefcase', 'star', 'heart', 'flag', 'bookmark', 'receipt', 'truck',"
    " 'package', 'users', 'tag', 'archive'"
)


def upgrade(scope: MigrationScope) -> None:
    """Add the parent, the separator, the icon and the colour."""
    del scope
    op.add_column(TABLE, sa.Column("parent_id", sa.Uuid(), nullable=True))
    op.add_column(TABLE, sa.Column("separator", sa.Text(), server_default="/", nullable=False))
    op.add_column(TABLE, sa.Column("icon", sa.Text(), server_default="folder", nullable=False))
    op.add_column(TABLE, sa.Column("color", sa.Text(), server_default="gray", nullable=False))
    op.create_foreign_key(
        op.f("fk_mail_folders_parent_id_mail_folders"),
        TABLE,
        TABLE,
        ["parent_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_mail_folders_parent_id"), TABLE, ["parent_id"])
    op.create_check_constraint(op.f("ck_mail_folders_icon_known"), TABLE, f"icon IN ({ICONS})")
    op.create_check_constraint(op.f("ck_mail_folders_color_known"), TABLE, f"color IN ({COLORS})")
    op.create_check_constraint(
        op.f("ck_mail_folders_separator_short"), TABLE, "length(separator) BETWEEN 1 AND 4"
    )


def downgrade(scope: MigrationScope) -> None:
    """Drop them again."""
    del scope
    for name in ("separator_short", "color_known", "icon_known"):
        op.drop_constraint(op.f(f"ck_mail_folders_{name}"), TABLE, type_="check")
    op.drop_index(op.f("ix_mail_folders_parent_id"), table_name=TABLE)
    op.drop_constraint(op.f("fk_mail_folders_parent_id_mail_folders"), TABLE, type_="foreignkey")
    for column in ("color", "icon", "separator", "parent_id"):
        op.drop_column(TABLE, column)
