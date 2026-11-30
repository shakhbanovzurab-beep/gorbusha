"""Several pinned messages per conversation, with their order (G4.2, Telegram-like pins).

The old single `conversations.pinned_message_id` becomes the first row of the new table, so a
chat that was pinned before the release opens with the same message pinned and a stable
position. The old column stays: an older client still reads the first pin, while the new API
returns the whole ordered list.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    ENABLE_ROW_SECURITY,
    EVERY_HOME,
    MigrationScope,
    grant_to_application,
    grant_to_sweeper,
    run_ddl,
    runs_in,
)

revision: str = "c2d3e4f5a6b7"
down_revision: str | None = "c1d2e3f4a5b6"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLE = "message_pins"
POLICY = "conversation_access"
# The same pair rule as the other children of a conversation: either side reads and writes.
READ = (
    "store_org_id = (SELECT app_org_id()) "
    "OR supplier_org_id = (SELECT app_org_id()) "
    "OR store_org_id = ANY ((SELECT app_member_org_ids())::uuid[]) "
    "OR supplier_org_id = ANY ((SELECT app_member_org_ids())::uuid[])"
)
WRITE = "store_org_id = (SELECT app_org_id()) OR supplier_org_id = (SELECT app_org_id())"
CREATE_POLICY = (
    "CREATE POLICY %(policy)s ON %(table)s USING (" + READ + ") WITH CHECK (" + WRITE + ")"
)


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the ordered pins and carry the old single pin into it."""
    op.create_table(
        TABLE,
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("store_org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("pinned_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("position", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("conversation_id", "message_id", name=op.f("pk_message_pins")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_message_pins_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f("fk_message_pins_message_id_messages"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("position >= 0", name=op.f("ck_message_pins_position_not_negative")),
    )
    op.create_index("ix_message_pins_conversation", TABLE, ["conversation_id", "position"])
    op.execute(
        sa.text(
            "INSERT INTO message_pins "
            "(conversation_id, message_id, store_org_id, supplier_org_id, position) "
            "SELECT id, pinned_message_id, store_org_id, supplier_org_id, 1 "
            "FROM conversations WHERE pinned_message_id IS NOT NULL "
            "ON CONFLICT DO NOTHING"
        )
    )
    run_ddl(ENABLE_ROW_SECURITY, table=TABLE)
    run_ddl(CREATE_POLICY, table=TABLE, policy=POLICY)
    grant_to_application(scope, TABLE)
    grant_to_sweeper(TABLE, ("SELECT",))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the ordered pins; the old single column is still there."""
    del scope
    op.drop_index("ix_message_pins_conversation", table_name=TABLE)
    op.drop_table(TABLE)
