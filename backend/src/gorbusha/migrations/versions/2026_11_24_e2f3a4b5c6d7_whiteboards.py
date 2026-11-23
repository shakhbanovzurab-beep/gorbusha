"""Whiteboards and their scenes (G8.13)."""

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    grant_to_application,
    revoke_from_application,
    runs_in,
)

revision: str = "e2f3a4b5c6d7"
down_revision: str | None = "d1e2f3a4b5c6"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLES = ("whiteboards", "whiteboard_scenes")
POLICY = "whiteboard_scope"
DROP = "DROP POLICY %(policy)s ON %(table)s"
CREATE = (
    "CREATE POLICY %(policy)s ON %(table)s "
    "USING (org_id = (SELECT app_org_id()) "
    "OR (org_id IS NULL AND user_id = (SELECT app_user_id()))) "
    "WITH CHECK (org_id = (SELECT app_org_id()) "
    "OR (org_id IS NULL AND user_id = (SELECT app_user_id())))"
)


def moment(name: str, *, default_now: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=False,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the boards and scenes with their account/person policy."""
    op.create_table(
        "whiteboards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        moment("created_at", default_now=True),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_whiteboards")),
        sa.CheckConstraint(
            "length(title) BETWEEN 1 AND 120", name=op.f("ck_whiteboards_title_length")
        ),
    )
    op.create_index(
        "ix_whiteboards_org",
        "whiteboards",
        ["org_id"],
        postgresql_where=sa.text("org_id IS NOT NULL"),
    )
    op.create_index("ix_whiteboards_user", "whiteboards", ["user_id", "updated_at"])
    op.create_table(
        "whiteboard_scenes",
        sa.Column("whiteboard_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=True),
        sa.Column("version", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column(
            "elements",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "files",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("whiteboard_id", name=op.f("pk_whiteboard_scenes")),
        sa.ForeignKeyConstraint(
            ["whiteboard_id"],
            ["whiteboards.id"],
            name=op.f("fk_whiteboard_scenes_whiteboard_id_whiteboards"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "version >= 0", name=op.f("ck_whiteboard_scenes_version_non_negative")
        ),
        sa.CheckConstraint(
            "jsonb_array_length(elements) <= 20000",
            name=op.f("ck_whiteboard_scenes_elements_count"),
        ),
        sa.CheckConstraint(
            "pg_column_size(elements) <= 4194304",
            name=op.f("ck_whiteboard_scenes_elements_size"),
        ),
        sa.CheckConstraint(
            "pg_column_size(files) <= 8388608", name=op.f("ck_whiteboard_scenes_files_size")
        ),
    )
    op.create_index("ix_whiteboard_scenes_org", "whiteboard_scenes", ["org_id"])
    for table in TABLES:
        op.execute(
            sa.text(
                "ALTER TABLE "
                + table
                + " ENABLE ROW LEVEL SECURITY"
            )
        )
        op.execute(sa.text(CREATE % {"policy": POLICY, "table": table}))
        grant_to_application(scope, table)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the boards and scenes."""
    for table in reversed(TABLES):
        op.execute(sa.text(DROP % {"policy": POLICY, "table": table}))
        revoke_from_application(scope, table)
        op.drop_table(table)
