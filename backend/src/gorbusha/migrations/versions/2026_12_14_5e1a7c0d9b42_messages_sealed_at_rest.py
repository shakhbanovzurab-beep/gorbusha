"""Messenger bodies sealed at rest; a hidden chat returns with a new message (ADR 0099).

`messages.sealed_body` and `conversations.last_message_sealed` hold the Fernet ciphertext of
a body and of the list preview; the plain columns stay for rows not sealed yet, which the
`messaging.seal_bodies` tick seals. `conversation_pins.hidden_through_seq` is the last
message a person hid the chat at: a newer message shows it again. The partial index keeps
the tick's search for unsealed rows cheap once they are few. The sweep role, which already
may select both tables, gets the read policy it lacked, so the tick finds their rows.

Rolling back first needs `MESSAGE_BODIES_SEALED=false` until the tick has opened every
sealed row; the downgrade refuses while one remains, so no ciphertext is dropped.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.migration_scope import (
    CREATE_SWEEPER_POLICY,
    DROP_POLICY,
    SWEEPER_ACCESS_POLICY,
    MigrationScope,
    run_ddl,
)

revision: str = "5e1a7c0d9b42"
down_revision: str | None = "254ed64cb1fd"
branch_labels: str | None = None
depends_on: str | None = None

INDEX = "ix_messages_unsealed"
SWEPT = ("messages", "conversations")
STILL_SEALED = """
    DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM messages WHERE sealed_body IS NOT NULL)
           OR EXISTS (SELECT 1 FROM conversations WHERE last_message_sealed IS NOT NULL) THEN
            RAISE EXCEPTION 'messages are still sealed: set MESSAGE_BODIES_SEALED=false first';
        END IF;
    END $$;
"""


def upgrade(scope: MigrationScope) -> None:
    """Add the ciphertext columns, the unsealed index and the hidden chat's sequence."""
    del scope
    op.add_column("messages", sa.Column("sealed_body", sa.LargeBinary(), nullable=True))
    op.add_column(
        "conversations", sa.Column("last_message_sealed", sa.LargeBinary(), nullable=True)
    )
    op.add_column(
        "conversation_pins",
        sa.Column("hidden_through_seq", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute(
        "UPDATE conversation_pins AS pin SET hidden_through_seq = c.last_seq "
        "FROM conversations AS c WHERE c.id = pin.conversation_id AND pin.hidden"
    )
    op.create_index(INDEX, "messages", ["id"], postgresql_where=sa.text("sealed_body IS NULL"))
    for table in SWEPT:
        run_ddl(CREATE_SWEEPER_POLICY, table=table, policy=SWEEPER_ACCESS_POLICY, role=SWEEPER_ROLE)


def downgrade(scope: MigrationScope) -> None:
    """Drop the columns once nothing sealed remains."""
    del scope
    op.execute(STILL_SEALED)
    for table in SWEPT:
        run_ddl(DROP_POLICY, table=table, policy=SWEEPER_ACCESS_POLICY)
    op.drop_index(INDEX, table_name="messages")
    op.drop_column("conversation_pins", "hidden_through_seq")
    op.drop_column("conversations", "last_message_sealed")
    op.drop_column("messages", "sealed_body")
