"""The admin deletes an account at once: the audit log learns `account_deleted` (ADR 0095).

The deletion itself reuses the erasure saga's table and states; only the check of the audit
log's actions changes. The downgrade removes the new action's rows first.
"""

from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "b9e0f1a2c3d4"
down_revision: str | None = "a8d9e0f1b2c3"
branch_labels: str | None = None
depends_on: str | None = None

AUDIT_TABLE = "operator_audit_events"
AUDIT_CHECK = "ck_operator_audit_events_action_known"
AUDIT_BEFORE = (
    "'operator_roles_changed', 'account_blocked', 'account_unblocked', 'account_banned', "
    "'account_transfer_requested', 'account_transfer_cancelled', 'files_listed', 'file_restored', "
    "'meetings_listed', 'meeting_restored', 'eval_case_read', 'room_closed', "
    "'room_participant_removed', 'account_opened', 'password_assigned'"
)
AUDIT_AFTER = AUDIT_BEFORE + ", 'account_deleted'"


def upgrade(scope: MigrationScope) -> None:
    """Allow the new action in the audit log."""
    del scope
    op.drop_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, type_="check")
    op.create_check_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, f"action IN ({AUDIT_AFTER})")


def downgrade(scope: MigrationScope) -> None:
    """Return the previous check; the new action's rows go first."""
    del scope
    op.execute("DELETE FROM operator_audit_events WHERE action = 'account_deleted'")
    op.drop_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, type_="check")
    op.create_check_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, f"action IN ({AUDIT_BEFORE})")
