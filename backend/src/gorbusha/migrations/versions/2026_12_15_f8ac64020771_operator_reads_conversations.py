"""The administrator's Leo reads conversations: the audit log learns three actions (ADR 0098 LO-D6).

`conversation_read` names a messenger conversation the operator's Leo read, `leo_threads_listed`
the person whose Leo threads it listed, `leo_thread_read` the thread it read — ids only, never
the text. Only the check of the audit log's actions changes; the downgrade removes the new
actions' rows first.
"""

from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "f8ac64020771"
down_revision: str | None = "ce3a235c9e96"
branch_labels: str | None = None
depends_on: str | None = None

AUDIT_TABLE = "operator_audit_events"
AUDIT_CHECK = "ck_operator_audit_events_action_known"
AUDIT_BEFORE = (
    "'operator_roles_changed', 'account_blocked', 'account_unblocked', 'account_banned', "
    "'account_transfer_requested', 'account_transfer_cancelled', 'files_listed', 'file_restored', "
    "'meetings_listed', 'meeting_restored', 'eval_case_read', 'room_closed', "
    "'room_participant_removed', 'account_opened', 'password_assigned', 'account_deleted'"
)
NEW_ACTIONS = "'conversation_read', 'leo_threads_listed', 'leo_thread_read'"
AUDIT_AFTER = f"{AUDIT_BEFORE}, {NEW_ACTIONS}"


def upgrade(scope: MigrationScope) -> None:
    """Allow the new actions in the audit log."""
    del scope
    op.drop_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, type_="check")
    op.create_check_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, f"action IN ({AUDIT_AFTER})")


def downgrade(scope: MigrationScope) -> None:
    """Return the previous check; the new actions' rows go first."""
    del scope
    op.execute(
        "DELETE FROM operator_audit_events "
        "WHERE action IN ('conversation_read', 'leo_threads_listed', 'leo_thread_read')"
    )
    op.drop_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, type_="check")
    op.create_check_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, f"action IN ({AUDIT_BEFORE})")
