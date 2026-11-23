"""Conversations and messages, their files, reactions, pins, blocks and read state (G4.1).

A conversation names both accounts — the store and the supplier — on every row, so row-level
security admits a row to those two and to nobody else. The application reads rows of either
side and writes only rows of its account; the sweep role sees every row. `last_seq` is the
conversation's gapless counter. A deleted message attachment leaves its held object in
`message_attachment_releases` by a trigger, so messaging gives it back to files.
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    ENABLE_ROW_SECURITY,
    EVERY_HOME,
    MigrationScope,
    disable_user_isolation,
    enable_user_isolation,
    grant_to_application,
    grant_to_sweeper,
    revoke_from_application,
    revoke_from_sweeper,
    run_ddl,
    runs_in,
)

revision: str = "b6f7a8c9d0e1"
down_revision: str | None = "a5e6f7b8c9d0"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

KINDS = "'direct', 'support'"
MESSAGE_KINDS = "'text', 'image', 'video', 'document', 'audio', 'video_note', 'location'"
SHARED = (
    "conversations",
    "messages",
    "message_attachments",
    "message_reactions",
    "conversation_reads",
    "conversation_pins",
    "conversation_blocks",
)
RELEASES = "message_attachment_releases"
POLICY = "conversation_access"
READ = (
    "store_org_id = (SELECT app_org_id()) "
    "OR supplier_org_id = (SELECT app_org_id()) "
    "OR store_org_id = ANY ((SELECT app_member_org_ids())::uuid[]) "
    "OR supplier_org_id = ANY ((SELECT app_member_org_ids())::uuid[])"
)
SIDE_WRITE = "store_org_id = (SELECT app_org_id()) OR supplier_org_id = (SELECT app_org_id())"
ACTOR_WRITE = "org_id = (SELECT app_org_id())"
CREATE_SIDE_POLICY = (
    "CREATE POLICY %(policy)s ON %(table)s USING (" + READ + ") WITH CHECK (" + SIDE_WRITE + ")"
)
CREATE_ACTOR_POLICY = (
    "CREATE POLICY %(policy)s ON %(table)s USING (" + READ + ") WITH CHECK (" + ACTOR_WRITE + ")"
)
DROP_POLICY = "DROP POLICY %(policy)s ON %(table)s"
RELEASED_FUNCTION = """
CREATE FUNCTION messaging_attachment_released() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
BEGIN
    INSERT INTO message_attachment_releases (held_object_id, user_id)
    VALUES (OLD.held_object_id, OLD.user_id)
    ON CONFLICT (held_object_id) DO NOTHING;
    RETURN NULL;
END
$$
"""
RELEASED_TRIGGER = """
CREATE TRIGGER message_attachments_released AFTER DELETE ON message_attachments
FOR EACH ROW EXECUTE FUNCTION messaging_attachment_released()
"""


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    """A check constraint named by the project's convention."""
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def moment(name: str, *, default_now: bool = False, nullable: bool = False) -> sa.Column[datetime]:
    """A timestamp with a time zone."""
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=nullable,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the messaging tables and open them to the two sides of a conversation."""
    _conversations()
    _messages()
    _attachments()
    _reactions()
    _reads()
    _pins()
    _blocks()
    _releases()
    actor_tables = {"conversation_reads", "conversation_pins", "conversation_blocks"}
    for table in SHARED:
        run_ddl(ENABLE_ROW_SECURITY, table=table)
        run_ddl(
            CREATE_ACTOR_POLICY if table in actor_tables else CREATE_SIDE_POLICY,
            table=table,
            policy=POLICY,
        )
        grant_to_application(scope, table)
        grant_to_sweeper(table, ("SELECT",))
    enable_user_isolation(RELEASES)
    grant_to_application(scope, RELEASES)
    grant_to_sweeper(RELEASES, ("SELECT",))
    op.execute(RELEASED_FUNCTION)
    op.execute(RELEASED_TRIGGER)


def _conversations() -> None:
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), server_default="direct", nullable=False),
        sa.Column("store_org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("store_name", sa.Text(), nullable=False),
        sa.Column("store_phone", sa.Text(), server_default="", nullable=False),
        sa.Column("supplier_name", sa.Text(), nullable=False),
        sa.Column("supplier_phone", sa.Text(), server_default="", nullable=False),
        sa.Column("pinned_message_id", sa.Uuid(), nullable=True),
        sa.Column("last_seq", sa.Integer(), server_default=sa.text("0"), nullable=False),
        moment("last_message_at", nullable=True),
        sa.Column("last_message_kind", sa.Text(), nullable=True),
        sa.Column("last_message_text", sa.Text(), server_default="", nullable=False),
        sa.Column("last_message_sender_org_id", sa.Uuid(), nullable=True),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
        check("conversations", f"kind IN ({KINDS})", "kind_known"),
        check("conversations", "length(store_name) BETWEEN 1 AND 120", "store_name_length"),
        check("conversations", "length(supplier_name) BETWEEN 1 AND 120", "supplier_name_length"),
        check("conversations", "length(store_phone) <= 40", "store_phone_length"),
        check("conversations", "length(supplier_phone) <= 40", "supplier_phone_length"),
        check("conversations", "last_seq >= 0", "last_seq_not_negative"),
        check(
            "conversations",
            f"last_message_kind IS NULL OR last_message_kind IN ({MESSAGE_KINDS})",
            "last_kind_known",
        ),
        check("conversations", "length(last_message_text) <= 200", "last_text_length"),
        sa.UniqueConstraint("store_org_id", "supplier_org_id", name=op.f("uq_conversations_pair")),
    )
    op.create_index("ix_conversations_store", "conversations", ["store_org_id", "last_message_at"])
    op.create_index(
        "ix_conversations_supplier",
        "conversations",
        ["supplier_org_id", "last_message_at"],
    )


def _messages() -> None:
    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("store_org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("sender_org_id", sa.Uuid(), nullable=False),
        sa.Column("sender_user_id", sa.Uuid(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("client_id", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "body",
            sa.dialects.postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("reply_to_id", sa.Uuid(), nullable=True),
        sa.Column("forwarded_from", sa.Text(), nullable=True),
        moment("edited_at", nullable=True),
        moment("deleted_at", nullable=True),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_messages")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_messages_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reply_to_id"],
            ["messages.id"],
            name=op.f("fk_messages_reply_to_id_messages"),
            ondelete="SET NULL",
        ),
        check("messages", "seq >= 1", "seq_positive"),
        check("messages", f"kind IN ({MESSAGE_KINDS})", "kind_known"),
        check("messages", "length(client_id) BETWEEN 1 AND 128", "client_id_length"),
        check(
            "messages",
            "forwarded_from IS NULL OR length(forwarded_from) <= 120",
            "forwarded_length",
        ),
        sa.UniqueConstraint("conversation_id", "seq", name=op.f("uq_messages_conversation_seq")),
        sa.UniqueConstraint(
            "conversation_id",
            "sender_user_id",
            "client_id",
            name=op.f("uq_messages_client"),
        ),
    )
    op.create_index("ix_messages_conversation_seq", "messages", ["conversation_id", "seq"])
    op.create_index("ix_messages_conversation_time", "messages", ["conversation_id", "created_at"])


def _attachments() -> None:
    op.create_table(
        "message_attachments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("store_org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("held_object_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("image", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_message_attachments")),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f("fk_message_attachments_message_id_messages"),
            ondelete="CASCADE",
        ),
        check("message_attachments", "length(name) BETWEEN 1 AND 500", "name_length"),
        check("message_attachments", "length(content_type) BETWEEN 1 AND 255", "type_length"),
        check("message_attachments", "size_bytes >= 0", "size_not_negative"),
        check("message_attachments", "position BETWEEN 0 AND 9", "position_range"),
        sa.UniqueConstraint("held_object_id", name=op.f("uq_message_attachments_held")),
    )
    op.create_index(
        "ix_message_attachments_message", "message_attachments", ["message_id", "position"]
    )
    op.create_index(
        "ix_message_attachments_conversation", "message_attachments", ["conversation_id"]
    )
    op.create_index("ix_message_attachments_user", "message_attachments", ["user_id"])


def _reactions() -> None:
    op.create_table(
        "message_reactions",
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("store_org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("emoji", sa.Text(), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("message_id", "user_id", name=op.f("pk_message_reactions")),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f("fk_message_reactions_message_id_messages"),
            ondelete="CASCADE",
        ),
        check("message_reactions", "length(emoji) BETWEEN 1 AND 32", "emoji_length"),
    )
    op.create_index("ix_message_reactions_message", "message_reactions", ["message_id"])
    op.create_index("ix_message_reactions_conversation", "message_reactions", ["conversation_id"])


def _reads() -> None:
    op.create_table(
        "conversation_reads",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("store_org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("last_read_seq", sa.Integer(), server_default=sa.text("0"), nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("conversation_id", "user_id", name=op.f("pk_conversation_reads")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_reads_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        check("conversation_reads", "last_read_seq >= 0", "seq_not_negative"),
    )
    op.create_index(
        "ix_conversation_reads_org", "conversation_reads", ["conversation_id", "org_id"]
    )


def _pins() -> None:
    op.create_table(
        "conversation_pins",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("store_org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("pinned", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("hidden", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("conversation_id", "org_id", name=op.f("pk_conversation_pins")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_pins_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_conversation_pins_org", "conversation_pins", ["org_id"])


def _blocks() -> None:
    op.create_table(
        "conversation_blocks",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("store_org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("conversation_id", "org_id", name=op.f("pk_conversation_blocks")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_blocks_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
    )


def _releases() -> None:
    op.create_table(
        "message_attachment_releases",
        sa.Column("held_object_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("held_object_id", name=op.f("pk_message_attachment_releases")),
    )
    op.create_index(
        "ix_message_attachment_releases_user", "message_attachment_releases", ["user_id"]
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the messaging tables and the release queue."""
    op.execute("DROP TRIGGER message_attachments_released ON message_attachments")
    op.execute("DROP FUNCTION messaging_attachment_released()")
    revoke_from_sweeper(RELEASES)
    revoke_from_application(scope, RELEASES)
    disable_user_isolation(RELEASES)
    for table in reversed(SHARED):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        run_ddl(DROP_POLICY, table=table, policy=POLICY)
    op.drop_table(RELEASES)
    op.drop_table("conversation_blocks")
    op.drop_table("conversation_pins")
    op.drop_table("conversation_reads")
    op.drop_table("message_reactions")
    op.drop_table("message_attachments")
    op.drop_table("messages")
    op.drop_table("conversations")
