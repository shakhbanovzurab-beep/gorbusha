"""The mail client: labels, drafts, Leo's readings, the style profile and full-text search.

ADR 0100. Folders keep their server name beside the decoded one and their UIDNEXT; messages
gain their reply headers, `\\Answered`, the bulk mark and a generated search vector over the
subject, the sender and the first 200 000 characters of the text (`simple`: no language).
Labels are the platform's own; drafts and their files live on the platform until sent.
A reading is Leo's view of one message with the person's handling of it. The upload purpose
`mail_attachment` carries a draft's files.
"""

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import (
    MigrationScope,
    disable_company_isolation,
    enable_company_isolation,
    grant_to_application,
    revoke_from_application,
)

revision: str = "8c3d5e7f9a1b"
down_revision: str | None = "5e1a7c0d9b42"
branch_labels: str | None = None
depends_on: str | None = None

TABLES = (
    "mail_labels",
    "mail_message_labels",
    "mail_drafts",
    "mail_draft_attachments",
    "mail_readings",
    "mail_sender_feedback",
    "mail_style_profiles",
)
OLD_PURPOSES = (
    "'file_manager', 'recording', 'leo_attachment', 'ticket_attachment', 'workspace_upload', "
    "'app_build', 'task_attachment', 'message_attachment', 'price_list'"
)
PURPOSES = f"{OLD_PURPOSES}, 'mail_attachment'"
SEARCH = (
    "to_tsvector('simple'::regconfig, ((((((COALESCE(subject, ''::text) || ' '::text) "
    "|| COALESCE(from_name, ''::text)) || ' '::text) || COALESCE(from_address, ''::text)) "
    "|| ' '::text) || \"left\"(COALESCE(body_text, ''::text), 200000)))"
)
COLORS = "'gray', 'red', 'orange', 'yellow', 'green', 'teal', 'blue', 'violet', 'pink'"


def moment(name: str, *, default_now: bool = False, nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=nullable,
    )


def org_column() -> sa.Column[Any]:
    return sa.Column("org_id", sa.Uuid(), nullable=False)


def upgrade(scope: MigrationScope) -> None:
    """Extend folders and messages, create the client's tables, allow the upload purpose."""
    _extend_folders_and_messages()
    _labels()
    _drafts()
    _draft_files()
    _readings()
    _feedback_and_style()
    for table in TABLES:
        enable_company_isolation(table)
        grant_to_application(scope, table)
    _purpose(PURPOSES)


def downgrade(scope: MigrationScope) -> None:
    """Drop the client's tables and columns and the upload purpose."""
    op.execute(sa.text("DELETE FROM uploads WHERE purpose = 'mail_attachment'"))
    _purpose(OLD_PURPOSES)
    for table in reversed(TABLES):
        revoke_from_application(scope, table)
        disable_company_isolation(table)
        op.drop_table(table)
    op.drop_index("ix_mail_messages_search", table_name="mail_messages")
    op.drop_index("ix_mail_messages_attachments", table_name="mail_messages")
    op.drop_index("ix_mail_messages_org_message_id", table_name="mail_messages")
    for column in ("search", "bulk", "answered", "reference_ids", "in_reply_to"):
        op.drop_column("mail_messages", column)
    op.drop_constraint("uq_mail_folders_org_remote", "mail_folders", type_="unique")
    op.drop_column("mail_folders", "uid_next")
    op.drop_column("mail_folders", "remote_name")
    op.drop_column("mailboxes", "last_synced_at")


def _extend_folders_and_messages() -> None:
    op.add_column("mailboxes", moment("last_synced_at", nullable=True))
    op.add_column("mail_folders", sa.Column("remote_name", sa.Text(), nullable=True))
    op.add_column("mail_folders", sa.Column("uid_next", sa.BigInteger(), nullable=True))
    op.execute(sa.text("UPDATE mail_folders SET remote_name = name"))
    op.alter_column("mail_folders", "remote_name", nullable=False)
    op.create_unique_constraint(
        "uq_mail_folders_org_remote", "mail_folders", ["org_id", "remote_name"]
    )
    op.add_column("mail_messages", sa.Column("in_reply_to", sa.Text(), nullable=True))
    op.add_column("mail_messages", sa.Column("reference_ids", sa.Text(), nullable=True))
    op.add_column(
        "mail_messages",
        sa.Column("answered", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "mail_messages",
        sa.Column("bulk", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "mail_messages",
        sa.Column(
            "search",
            postgresql.TSVECTOR(),
            sa.Computed(SEARCH, persisted=True),
            nullable=True,
        ),
    )
    op.create_index("ix_mail_messages_search", "mail_messages", ["search"], postgresql_using="gin")
    op.create_index(
        "ix_mail_messages_attachments",
        "mail_messages",
        ["org_id", "sent_at"],
        postgresql_where=sa.text("has_attachments AND NOT deleted"),
    )
    op.create_index("ix_mail_messages_org_message_id", "mail_messages", ["org_id", "message_id"])


def _labels() -> None:
    op.create_table(
        "mail_labels",
        sa.Column("id", sa.Uuid(), nullable=False),
        org_column(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("color", sa.Text(), server_default="gray", nullable=False),
        moment("created_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mail_labels")),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_mail_labels_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("length(name) BETWEEN 1 AND 60", name=op.f("ck_mail_labels_name")),
        sa.CheckConstraint(f"color IN ({COLORS})", name=op.f("ck_mail_labels_color_known")),
    )
    op.create_index(
        "uq_mail_labels_org_name", "mail_labels", ["org_id", sa.text("lower(name)")], unique=True
    )
    op.create_table(
        "mail_message_labels",
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("label_id", sa.Uuid(), nullable=False),
        org_column(),
        sa.PrimaryKeyConstraint("message_id", "label_id", name=op.f("pk_mail_message_labels")),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["mail_messages.id"],
            name=op.f("fk_mail_message_labels_message_id_mail_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["label_id"],
            ["mail_labels.id"],
            name=op.f("fk_mail_message_labels_label_id_mail_labels"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_mail_message_labels_org_id_organizations"),
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_mail_message_labels_label", "mail_message_labels", ["label_id"])


def _drafts() -> None:
    op.create_table(
        "mail_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        org_column(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.Text(), server_default="new", nullable=False),
        sa.Column("source_message_id", sa.Uuid(), nullable=True),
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
        sa.Column(
            "bcc_addresses",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("subject", sa.Text(), server_default="", nullable=False),
        sa.Column("html", sa.Text(), server_default="", nullable=False),
        sa.Column("text", sa.Text(), server_default="", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        moment("created_at", default_now=True),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mail_drafts")),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_mail_drafts_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_message_id"],
            ["mail_messages.id"],
            name=op.f("fk_mail_drafts_source_message_id_mail_messages"),
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "mode IN ('new', 'reply', 'reply_all', 'forward')", name=op.f("ck_mail_drafts_mode")
        ),
        sa.CheckConstraint("length(subject) <= 1000", name=op.f("ck_mail_drafts_subject")),
        sa.CheckConstraint("length(html) <= 2000000", name=op.f("ck_mail_drafts_html")),
        sa.CheckConstraint("length(text) <= 1000000", name=op.f("ck_mail_drafts_text")),
    )
    op.create_index("ix_mail_drafts_org_updated", "mail_drafts", ["org_id", "updated_at"])


def _draft_files() -> None:
    op.create_table(
        "mail_draft_attachments",
        sa.Column("id", sa.Uuid(), nullable=False),
        org_column(),
        sa.Column("draft_id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        sa.Column("inline", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        moment("created_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mail_draft_attachments")),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_mail_draft_attachments_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["draft_id"],
            ["mail_drafts.id"],
            name=op.f("fk_mail_draft_attachments_draft_id_mail_drafts"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "length(filename) BETWEEN 1 AND 255", name=op.f("ck_mail_draft_attachments_filename")
        ),
        sa.CheckConstraint("size_bytes > 0", name=op.f("ck_mail_draft_attachments_size_positive")),
    )
    op.create_index("ix_mail_draft_attachments_draft", "mail_draft_attachments", ["draft_id"])


def _readings() -> None:
    op.create_table(
        "mail_readings",
        sa.Column("message_id", sa.Uuid(), nullable=False),
        org_column(),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("triage", sa.Text(), nullable=True),
        sa.Column("urgency", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), server_default="", nullable=False),
        sa.Column("action", sa.Text(), server_default="", nullable=False),
        sa.Column("consequence", sa.Text(), server_default="", nullable=False),
        sa.Column("summary", sa.Text(), server_default="", nullable=False),
        moment("reply_by", nullable=True),
        sa.Column(
            "details", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("user_triage", sa.Text(), nullable=True),
        moment("done_at", nullable=True),
        moment("snoozed_until", nullable=True),
        moment("created_at", default_now=True),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("message_id", name=op.f("pk_mail_readings")),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["mail_messages.id"],
            name=op.f("fk_mail_readings_message_id_mail_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_mail_readings_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'ready', 'failed', 'skipped')",
            name=op.f("ck_mail_readings_status"),
        ),
        sa.CheckConstraint(
            "triage IS NULL OR triage IN ('needs_you', 'fyi', 'low')",
            name=op.f("ck_mail_readings_triage"),
        ),
        sa.CheckConstraint(
            "user_triage IS NULL OR user_triage IN ('needs_you', 'fyi', 'low')",
            name=op.f("ck_mail_readings_user_triage"),
        ),
        sa.CheckConstraint(
            "urgency IS NULL OR urgency IN ('high', 'medium', 'low')",
            name=op.f("ck_mail_readings_urgency"),
        ),
        sa.CheckConstraint(
            "source IS NULL OR source IN ('model', 'rules')", name=op.f("ck_mail_readings_source")
        ),
    )
    op.create_index("ix_mail_readings_org_triage", "mail_readings", ["org_id", "triage"])
    op.create_index(
        "ix_mail_readings_pending",
        "mail_readings",
        ["org_id", "created_at"],
        postgresql_where=sa.text("status = 'pending'"),
    )


def _feedback_and_style() -> None:
    op.create_table(
        "mail_sender_feedback",
        org_column(),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("dismissed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("confirmed", sa.Integer(), server_default="0", nullable=False),
        moment("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("org_id", "address", name=op.f("pk_mail_sender_feedback")),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_mail_sender_feedback_org_id_organizations"),
            ondelete="CASCADE",
        ),
    )
    op.create_table(
        "mail_style_profiles",
        org_column(),
        sa.Column(
            "profile", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("samples", sa.Integer(), server_default="0", nullable=False),
        sa.Column("sent_total", sa.Integer(), server_default="0", nullable=False),
        moment("built_at", default_now=True),
        sa.PrimaryKeyConstraint("org_id", name=op.f("pk_mail_style_profiles")),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_mail_style_profiles_org_id_organizations"),
            ondelete="CASCADE",
        ),
    )


def _purpose(values: str) -> None:
    op.drop_constraint(op.f("ck_uploads_purpose_known"), "uploads", type_="check")
    op.create_check_constraint(
        op.f("ck_uploads_purpose_known"), "uploads", f"purpose IN ({values})"
    )
