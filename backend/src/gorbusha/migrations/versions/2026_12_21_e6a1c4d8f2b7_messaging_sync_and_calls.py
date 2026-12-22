"""Message revisions, delivery receipts and the server's call registry (ADR 0112).

`conversations.revision` counts every change of a conversation's messages, and each message
keeps the revision of its last change, so a client that was away asks for "everything after
revision N" and gets edits, reactions and deletions, not only new messages. Rows written
before this revision keep 0: a client that never saw them reads them from the history.

`conversation_reads.last_delivered_seq` is how far a person's device has received the
conversation. `conversation_calls` is one row per call: who called, who answered first, when
the ringing or the silence ends, and how it finished. Everything here only adds.
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.migration_scope import (
    CREATE_SWEEPER_POLICY,
    ENABLE_ROW_SECURITY,
    SWEEPER_ACCESS_POLICY,
    MigrationScope,
    grant_to_application,
    grant_to_sweeper,
    revoke_from_application,
    revoke_from_sweeper,
    run_ddl,
)

revision: str = "e6a1c4d8f2b7"
down_revision: str | None = "d5f9b3a7c2e8"
branch_labels: str | None = None
depends_on: str | None = None

CALLS = "conversation_calls"
POLICY = "conversation_access"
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
DROP_POLICY = "DROP POLICY %(policy)s ON %(table)s"


def upgrade(scope: MigrationScope) -> None:
    """Add the revision and delivery columns and create the call registry."""
    zero = sa.text("0")
    op.add_column(
        "conversations", sa.Column("revision", sa.Integer(), server_default=zero, nullable=False)
    )
    op.add_column(
        "messages", sa.Column("revision", sa.Integer(), server_default=zero, nullable=False)
    )
    op.add_column(
        "conversation_reads",
        sa.Column("last_delivered_seq", sa.Integer(), server_default=zero, nullable=False),
    )
    op.create_index(
        "ix_messages_conversation_revision", "messages", ["conversation_id", "revision"]
    )
    _calls()
    run_ddl(ENABLE_ROW_SECURITY, table=CALLS)
    run_ddl(CREATE_POLICY, table=CALLS, policy=POLICY)
    run_ddl(CREATE_SWEEPER_POLICY, table=CALLS, policy=SWEEPER_ACCESS_POLICY, role=SWEEPER_ROLE)
    grant_to_application(scope, CALLS)
    grant_to_sweeper(CALLS, ("SELECT", "DELETE"))


def downgrade(scope: MigrationScope) -> None:
    """Drop the call registry and the added columns; messages themselves are untouched."""
    revoke_from_sweeper(CALLS)
    revoke_from_application(scope, CALLS)
    run_ddl(DROP_POLICY, table=CALLS, policy=SWEEPER_ACCESS_POLICY)
    run_ddl(DROP_POLICY, table=CALLS, policy=POLICY)
    op.drop_table(CALLS)
    op.drop_index("ix_messages_conversation_revision", table_name="messages")
    op.drop_column("conversation_reads", "last_delivered_seq")
    op.drop_column("messages", "revision")
    op.drop_column("conversations", "revision")


def _moment(name: str, *, default_now: bool = False) -> sa.Column[datetime]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=not default_now,
    )


def _check(sql: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(sql, name=op.f(f"ck_{CALLS}_{name}"))


def _calls() -> None:
    op.create_table(
        CALLS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("store_org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("caller_org_id", sa.Uuid(), nullable=False),
        sa.Column("caller_user_id", sa.Uuid(), nullable=False),
        sa.Column("answerer_user_id", sa.Uuid(), nullable=True),
        sa.Column("answerer_device", sa.Text(), nullable=True),
        sa.Column("media", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), server_default="ringing", nullable=False),
        sa.Column("outcome", sa.Text(), nullable=True),
        _moment("started_at", default_now=True),
        _moment("answered_at"),
        _moment("ended_at"),
        _moment("deadline_at"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{CALLS}")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f(f"fk_{CALLS}_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        _check("media IN ('audio', 'video')", "media_known"),
        _check("state IN ('ringing', 'active', 'ended')", "state_known"),
        _check("outcome IS NULL OR outcome IN ('ended', 'missed', 'declined')", "outcome_known"),
        _check("(state = 'ended') = (outcome IS NOT NULL)", "outcome_matches"),
        _check("(state = 'ended') = (ended_at IS NOT NULL)", "end_matches"),
        _check("length(answerer_device) <= 64", "device_length"),
    )
    op.create_index("ix_conversation_calls_conversation", CALLS, ["conversation_id"])
    op.create_index("ix_conversation_calls_caller", CALLS, ["caller_user_id"])
    op.create_index("ix_conversation_calls_answerer", CALLS, ["answerer_user_id"])
    op.create_index(
        "ix_conversation_calls_due",
        CALLS,
        ["deadline_at"],
        postgresql_where=sa.text("deadline_at IS NOT NULL"),
    )
