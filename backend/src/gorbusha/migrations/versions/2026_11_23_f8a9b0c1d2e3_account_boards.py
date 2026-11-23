"""Account boards: boards, their columns and placements become account-scoped (G8.2).

A board with `org_id` is shared by the account's members; a board without one stays the
creator's personal board. The row-level policy admits an account board to the transaction's
account and a personal board to its person only.
"""

from typing import Any

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, run_ddl, runs_in

revision: str = "f8a9b0c1d2e3"
down_revision: str | None = "e7f8a9b0c1d2"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLES = ("boards", "board_columns", "task_placements", "board_stickers")
POLICY = "board_scope"
USER_POLICY = "user_isolation"
DROP_POLICY = "DROP POLICY %(policy)s ON %(table)s"
CREATE_SCOPE = (
    "CREATE POLICY %(policy)s ON %(table)s "
    "USING (org_id = (SELECT app_org_id()) OR user_id = (SELECT app_user_id())) "
    "WITH CHECK (org_id = (SELECT app_org_id()) "
    "OR (org_id IS NULL AND user_id = (SELECT app_user_id())))"
)


def column() -> sa.Column[Any]:
    return sa.Column("org_id", sa.Uuid(), nullable=True)


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the account column and replace person isolation with board scope."""
    for table in TABLES:
        op.add_column(table, column())
    for table in ("boards", "board_columns", "board_stickers"):
        op.create_index(
            f"ix_{table}_org",
            table,
            ["org_id"],
            postgresql_where=sa.text("org_id IS NOT NULL"),
        )
    op.create_index(
        "ix_task_placements_org_board",
        "task_placements",
        ["org_id", "board_id"],
        postgresql_where=sa.text("org_id IS NOT NULL"),
    )
    # One card has one place on a board, whichever member put it there.
    op.execute(
        sa.text(
            "DELETE FROM task_placements a USING task_placements b "
            "WHERE a.board_id = b.board_id AND a.task_id = b.task_id "
            "AND (a.placed_at, a.user_id) > (b.placed_at, b.user_id)"
        )
    )
    op.create_index(
        "uq_task_placements_board_task",
        "task_placements",
        ["board_id", "task_id"],
        unique=True,
    )
    for table in TABLES:
        run_ddl(DROP_POLICY, table=table, policy=USER_POLICY)
        run_ddl(CREATE_SCOPE, table=table, policy=POLICY)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Return boards, columns and placements to person isolation."""
    for table in TABLES:
        run_ddl(DROP_POLICY, table=table, policy=POLICY)
    for table in TABLES:
        run_ddl(
            "CREATE POLICY %(policy)s ON %(table)s "
            "USING (user_id = (SELECT app_user_id())) "
            "WITH CHECK (user_id = (SELECT app_user_id()))",
            table=table,
            policy=USER_POLICY,
        )
    op.drop_index("uq_task_placements_board_task", table_name="task_placements")
    op.drop_index("ix_task_placements_org_board", table_name="task_placements")
    for table in ("board_stickers", "board_columns", "boards"):
        op.drop_index(f"ix_{table}_org", table_name=table)
    for table in reversed(TABLES):
        op.drop_column(table, "org_id")
