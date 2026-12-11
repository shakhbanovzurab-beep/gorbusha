"""Repair a conversation whose stored last sequence lags its messages.

A seeded or backfilled history could leave `conversations.last_seq` below the greatest
`messages.seq`, so the next send tried an existing number. The migration lifts the stored
cursor to the real maximum; a conversation without messages keeps its value.
"""

from typing import Final

from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "a1b2c3d4e5f6"
down_revision: str | None = "f3a4b5c6d7e8"
branch_labels: str | None = None
depends_on: str | None = None

REPAIR: Final = """
UPDATE conversations AS c
SET last_seq = m.max_seq
FROM (SELECT conversation_id, max(seq) AS max_seq FROM messages GROUP BY conversation_id) AS m
WHERE m.conversation_id = c.id AND c.last_seq < m.max_seq
"""


def upgrade(scope: MigrationScope) -> None:
    del scope
    op.execute(REPAIR)


def downgrade(scope: MigrationScope) -> None:
    del scope
