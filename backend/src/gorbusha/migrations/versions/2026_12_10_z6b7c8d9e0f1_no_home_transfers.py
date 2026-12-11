"""No account transfers between homes: the journal and the `transferring` state go (ADR 0094).

With one database there is no other home to move an account to. The journal table is
dropped and neither an account nor a directory entry may be `transferring` any more. The
application keeps deleting account rows: erasure's purge still removes them.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import (
    MigrationScope,
    grant_to_application,
    revoke_from_application,
)

revision: str = "z6b7c8d9e0f1"
down_revision: str | None = "z5a6b7c8d9e0"
branch_labels: str | None = None
depends_on: str | None = None

ACCOUNT_STATES = "'active', 'frozen', 'banned', 'deletion_scheduled', 'deleting', 'deleted'"
DIRECTORY_STATES = "'claimed', 'active', 'frozen', 'banned', 'deletion_scheduled', 'deleted'"
OLD_ACCOUNT_STATES = (
    "'active', 'frozen', 'banned', 'deletion_scheduled', 'deleting', 'transferring', 'deleted'"
)
OLD_DIRECTORY_STATES = (
    "'claimed', 'active', 'frozen', 'banned', 'deletion_scheduled', 'transferring', 'deleted'"
)
OPEN = "step IN ('freeze', 'copy', 'verify', 'switch', 'bump', 'purge', 'cancelling')"
STEPS = "'freeze', 'copy', 'verify', 'switch', 'bump', 'purge', 'cancelling', 'done', 'cancelled'"


def replace_state_check(table: str, states: str) -> None:
    """Swap the table's `state_known` check for one over `states`."""
    name = op.f(f"ck_{table}_state_known")
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, f"state IN ({states})")


def upgrade(scope: MigrationScope) -> None:
    """Drop the journal and narrow the account and directory states."""
    revoke_from_application(scope, "home_transfers")
    op.drop_table("home_transfers")
    replace_state_check("users", ACCOUNT_STATES)
    replace_state_check("directory_entries", DIRECTORY_STATES)


def downgrade(scope: MigrationScope) -> None:
    """Restore the states and the empty journal as they were."""
    replace_state_check("directory_entries", OLD_DIRECTORY_STATES)
    replace_state_check("users", OLD_ACCOUNT_STATES)
    op.create_table(
        "home_transfers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("from_home", sa.Text(), nullable=False),
        sa.Column("to_home", sa.Text(), nullable=False),
        sa.Column("step", sa.Text(), nullable=False),
        sa.Column("prior_state", sa.Text(), nullable=True),
        sa.Column("requested_by", sa.Uuid(), nullable=True),
        sa.Column(
            "requested_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "copied_owners", postgresql.ARRAY(sa.Text()), server_default="{}", nullable=False
        ),
        sa.Column("manifest", postgresql.JSONB(), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(f"step IN ({STEPS})", name=op.f("ck_home_transfers_step_known")),
        sa.CheckConstraint(
            "from_home IN ('ru', 'eu') AND to_home IN ('ru', 'eu') AND from_home <> to_home",
            name=op.f("ck_home_transfers_homes_differ"),
        ),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_home_transfers_attempts_not_negative")),
        sa.CheckConstraint(
            "(step IN ('done', 'cancelled')) = (finished_at IS NOT NULL)",
            name=op.f("ck_home_transfers_finished"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_home_transfers")),
    )
    op.create_index(
        "uq_home_transfers_open",
        "home_transfers",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text(OPEN),
    )
    op.create_index(
        "ix_home_transfers_due", "home_transfers", ["run_at", "id"], postgresql_where=sa.text(OPEN)
    )
    op.create_index("ix_home_transfers_finished", "home_transfers", ["finished_at"])
    grant_to_application(scope, "home_transfers", ("SELECT", "INSERT", "UPDATE", "DELETE"))
