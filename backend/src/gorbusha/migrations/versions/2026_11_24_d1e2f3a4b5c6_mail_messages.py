"""Mail folders, messages and attachments (G8.12)."""

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    disable_company_isolation,
    enable_company_isolation,
    grant_to_application,
    revoke_from_application,
    runs_in,
)

revision: str = "d1e2f3a4b5c6"
down_revision: str | None = "c9d0e1f2a3b4"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLES = ("mail_folders", "mail_messages", "mail_attachments")
ROLES = "'inbox', 'sent', 'drafts', 'trash', 'spam', 'archive', 'other'"


def moment(name: str, *, default_now: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=False,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the mail tables, their isolation and grants."""
    _folders()
    _messages()
    _attachments()
    for table in TABLES:
        enable_company_isolation(table)
        grant_to_application(scope, table)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the mail tables."""
    for table in reversed(TABLES):
        revoke_from_application(scope, table)
        disable_company_isolation(table)
        op.drop_table(table)


def _folders() -> None:
    op.create_table(
        "mail_folders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), server_default="other", nullable=False),
        sa.Column("uid_validity", sa.BigInteger(), nullable=True),
        sa.Column("last_uid", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("unread", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total", sa.Integer(), server_default="0", nullable=False),
        moment("created_at", default_now=True),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mail_folders")),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_mail_folders_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(f"role IN ({ROLES})", name=op.f("ck_mail_folders_role_known")),
        sa.CheckConstraint(
            "length(name) BETWEEN 1 AND 200", name=op.f("ck_mail_folders_name_length")
        ),
        sa.UniqueConstraint("org_id", "name", name="uq_mail_folders_org_name"),
    )
    op.create_index("ix_mail_folders_org_role", "mail_folders", ["org_id", "role"])


def _messages() -> None:
    op.create_table(
        "mail_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("folder_id", sa.Uuid(), nullable=False),
        sa.Column("uid", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.Text(), nullable=True),
        sa.Column("thread_key", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), server_default="", nullable=False),
        sa.Column("from_name", sa.Text(), server_default="", nullable=False),
        sa.Column("from_address", sa.Text(), nullable=False),
        sa.Column(
            "to_addresses",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "cc_addresses",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        moment("sent_at"),
        moment("received_at"),
        sa.Column("size_bytes", sa.Integer(), server_default="0", nullable=False),
        sa.Column("seen", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("starred", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("draft", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("has_attachments", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("snippet", sa.Text(), server_default="", nullable=False),
        sa.Column("body_text", sa.Text(), server_default="", nullable=False),
        sa.Column("body_html", sa.Text(), nullable=True),
        moment("created_at", default_now=True),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mail_messages")),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_mail_messages_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["folder_id"],
            ["mail_folders.id"],
            name=op.f("fk_mail_messages_folder_id_mail_folders"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("folder_id", "uid", name="uq_mail_messages_folder_uid"),
        sa.CheckConstraint("uid > 0", name=op.f("ck_mail_messages_uid_positive")),
        sa.CheckConstraint(
            "length(from_address) BETWEEN 3 AND 254",
            name=op.f("ck_mail_messages_from_length"),
        ),
        sa.CheckConstraint("length(subject) <= 1000", name=op.f("ck_mail_messages_subject_length")),
        sa.CheckConstraint("length(snippet) <= 500", name=op.f("ck_mail_messages_snippet_length")),
        sa.CheckConstraint("size_bytes >= 0", name=op.f("ck_mail_messages_size_non_negative")),
    )
    op.create_index(
        "ix_mail_messages_org_folder_time",
        "mail_messages",
        ["org_id", "folder_id", "sent_at"],
    )
    op.create_index("ix_mail_messages_org_thread", "mail_messages", ["org_id", "thread_key"])
    op.create_index(
        "ix_mail_messages_unread",
        "mail_messages",
        ["org_id", "seen"],
        postgresql_where=sa.text("NOT seen AND NOT deleted"),
    )


def _attachments() -> None:
    op.create_table(
        "mail_attachments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        sa.Column("content_id", sa.Text(), nullable=True),
        moment("created_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mail_attachments")),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_mail_attachments_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["mail_messages.id"],
            name=op.f("fk_mail_attachments_message_id_mail_messages"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "length(filename) BETWEEN 1 AND 255", name=op.f("ck_mail_attachments_filename_length")
        ),
        sa.CheckConstraint(
            "length(content_type) BETWEEN 1 AND 200",
            name=op.f("ck_mail_attachments_content_type_length"),
        ),
        sa.CheckConstraint("size_bytes >= 0", name=op.f("ck_mail_attachments_size_non_negative")),
    )
    op.create_index("ix_mail_attachments_org_message", "mail_attachments", ["org_id", "message_id"])
