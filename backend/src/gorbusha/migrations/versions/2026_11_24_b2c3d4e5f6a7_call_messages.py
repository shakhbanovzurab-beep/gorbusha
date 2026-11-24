"""Call events in the conversation (G4.2).

A finished, declined or missed call leaves one service message in the thread, so both
sides see it and the conversation list and unread counter already cover it.
"""

from typing import Final

from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "b2c3d4e5f6a7"
down_revision: str | None = "a1b2c3d4e5f6"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

KINDS: Final = "'text', 'image', 'video', 'document', 'audio', 'video_note', 'location', 'call'"
OLD_KINDS: Final = "'text', 'image', 'video', 'document', 'audio', 'video_note', 'location'"


@runs_in(EVERY_HOME)
def upgrade(scope: MigrationScope) -> None:
    del scope
    op.execute("ALTER TABLE messages DROP CONSTRAINT ck_messages_kind_known")
    op.execute(
        f"ALTER TABLE messages ADD CONSTRAINT ck_messages_kind_known CHECK (kind IN ({KINDS}))"
    )
    op.execute("ALTER TABLE conversations DROP CONSTRAINT ck_conversations_last_kind_known")
    op.execute(
        "ALTER TABLE conversations ADD CONSTRAINT ck_conversations_last_kind_known "
        f"CHECK (last_message_kind IS NULL OR last_message_kind IN ({KINDS}))"
    )


@runs_in(EVERY_HOME)
def downgrade(scope: MigrationScope) -> None:
    del scope
    op.execute("ALTER TABLE messages DROP CONSTRAINT ck_messages_kind_known")
    op.execute(
        f"ALTER TABLE messages ADD CONSTRAINT ck_messages_kind_known CHECK (kind IN ({OLD_KINDS}))"
    )
    op.execute("ALTER TABLE conversations DROP CONSTRAINT ck_conversations_last_kind_known")
    op.execute(
        "ALTER TABLE conversations ADD CONSTRAINT ck_conversations_last_kind_known "
        f"CHECK (last_message_kind IS NULL OR last_message_kind IN ({OLD_KINDS}))"
    )
