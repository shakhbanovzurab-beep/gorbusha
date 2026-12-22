"""Messages an account removed only from its own view (ADR 0113).

One row per message and account; the message itself stays for the other side. Both sides
read the rows, so an edit of a removed message is not sent to the side that removed it, and
an account writes only its own. This only adds: the running release ignores the table.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    ENABLE_ROW_SECURITY,
    MigrationScope,
    grant_to_application,
    grant_to_sweeper,
    revoke_from_application,
    revoke_from_sweeper,
    run_ddl,
)

revision: str = "a7d3e9b1c5f4"
down_revision: str | None = "f2b7d9e1a3c6"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "message_removals"
POLICY = "conversation_access"
READ = (
    "store_org_id = (SELECT app_org_id()) "
    "OR supplier_org_id = (SELECT app_org_id()) "
    "OR store_org_id = ANY ((SELECT app_member_org_ids())::uuid[]) "
    "OR supplier_org_id = ANY ((SELECT app_member_org_ids())::uuid[])"
)
WRITE = "org_id = (SELECT app_org_id())"
CREATE_POLICY = (
    "CREATE POLICY %(policy)s ON %(table)s USING (" + READ + ") WITH CHECK (" + WRITE + ")"
)


def upgrade(scope: MigrationScope) -> None:
    """Create the table and open it to the two sides of a conversation."""
    op.create_table(
        TABLE,
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("store_org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("message_id", "org_id", name=op.f(f"pk_{TABLE}")),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f(f"fk_{TABLE}_message_id_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f(f"fk_{TABLE}_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_message_removals_feed", TABLE, ["conversation_id", "org_id", "revision"])
    run_ddl(ENABLE_ROW_SECURITY, table=TABLE)
    run_ddl(CREATE_POLICY, table=TABLE, policy=POLICY)
    grant_to_application(scope, TABLE)
    grant_to_sweeper(TABLE, ("SELECT",))


def downgrade(scope: MigrationScope) -> None:
    """Drop the table; every removed message shows again."""
    revoke_from_sweeper(TABLE)
    revoke_from_application(scope, TABLE)
    op.drop_table(TABLE)
