"""Shareable invoice links that live three days (2026-12-21)."""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    MigrationScope,
    disable_company_isolation,
    drop_function,
    enable_company_isolation,
    grant_to_application,
    grant_to_sweeper,
    open_function,
    revoke_from_application,
    revoke_from_sweeper,
)

revision: str = "d5f9b3a7c2e8"
down_revision: str | None = "c4e8a2f6d1b9"
branch_labels: str | None = None
depends_on: str | None = None

PUBLIC_LINK = """
CREATE FUNCTION invoices_public_link(digest text)
RETURNS TABLE (object_key text, filename text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT l.object_key, l.filename
    FROM public.invoice_links AS l
    WHERE l.token_hash = digest
      AND l.expires_at > now()
$$
"""


def upgrade(scope: MigrationScope) -> None:
    """Create the links and the public lookup that bypasses RLS by token."""
    op.create_table(
        "invoice_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "length(token_hash) = 64", name=op.f("ck_invoice_links_token_hash_length")
        ),
        sa.CheckConstraint(
            "subject IN ('order', 'sale')", name=op.f("ck_invoice_links_subject_known")
        ),
        sa.CheckConstraint(
            "length(filename) BETWEEN 1 AND 255", name=op.f("ck_invoice_links_filename_length")
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_invoice_links_expires_after_creation")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invoice_links")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_invoice_links_token_hash")),
    )
    op.create_index("ix_invoice_links_expires_at", "invoice_links", ["expires_at"])
    op.create_index("ix_invoice_links_org", "invoice_links", ["org_id"])
    enable_company_isolation("invoice_links")
    grant_to_application(scope, "invoice_links", ("SELECT", "INSERT"))
    grant_to_sweeper("invoice_links", ("SELECT", "DELETE"))
    op.execute(PUBLIC_LINK)
    open_function("invoices_public_link", ("text",), (scope.application_role,))


def downgrade(scope: MigrationScope) -> None:
    """Drop the public lookup and the links."""
    drop_function("invoices_public_link", ("text",))
    revoke_from_sweeper("invoice_links")
    revoke_from_application(scope, "invoice_links")
    disable_company_isolation("invoice_links")
    op.drop_index("ix_invoice_links_org", table_name="invoice_links")
    op.drop_index("ix_invoice_links_expires_at", table_name="invoice_links")
    op.drop_table("invoice_links")
