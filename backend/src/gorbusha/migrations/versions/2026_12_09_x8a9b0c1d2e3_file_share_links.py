"""Public share links for personal files (2026-12-09)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    disable_user_isolation,
    drop_function,
    enable_user_isolation,
    grant_to_application,
    open_function,
    revoke_from_application,
    runs_in,
)

revision: str = "x8a9b0c1d2e3"
down_revision: str | None = "w7f8a9b0c1d2"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

PUBLIC_SHARE = """
CREATE FUNCTION files_public_share(digest text)
RETURNS TABLE (
    file_name text,
    content_type text,
    size_bytes bigint,
    password_hash text,
    object_key text
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT f.name, f.content_type, f.size_bytes, s.password_hash, f.object_key
    FROM public.file_share_links AS s
    JOIN public.storage_files AS f ON f.id = s.file_id
    WHERE s.token_hash = digest
      AND s.revoked_at IS NULL
      AND f.deleted_at IS NULL
      AND f.org_id IS NULL
      AND f.account_hidden = false
$$
"""


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the share links and the public lookup that bypasses RLS by token."""
    op.create_table(
        "file_share_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "length(token_hash) = 64", name=op.f("ck_file_share_links_token_hash_length")
        ),
        sa.CheckConstraint(
            "password_hash IS NULL OR length(password_hash) BETWEEN 1 AND 255",
            name=op.f("ck_file_share_links_password_hash_length"),
        ),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["storage_files.id"],
            name=op.f("fk_file_share_links_file_id_storage_files"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_file_share_links")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_file_share_links_token_hash")),
    )
    op.create_index("ix_file_share_links_file", "file_share_links", ["file_id"])
    op.create_index("ix_file_share_links_user", "file_share_links", ["user_id"])
    enable_user_isolation("file_share_links")
    grant_to_application(scope, "file_share_links")
    op.execute(PUBLIC_SHARE)
    open_function("files_public_share", ("text",), (scope.application_role,))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the public lookup and the share links."""
    drop_function("files_public_share", ("text",))
    revoke_from_application(scope, "file_share_links")
    disable_user_isolation("file_share_links")
    op.drop_index("ix_file_share_links_user", table_name="file_share_links")
    op.drop_index("ix_file_share_links_file", table_name="file_share_links")
    op.drop_table("file_share_links")
