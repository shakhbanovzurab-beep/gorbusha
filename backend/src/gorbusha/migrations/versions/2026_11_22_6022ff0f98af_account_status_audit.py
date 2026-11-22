"""Widen the workspace audit log to account block and unblock (G0.4).

The account status is the marketplace status of an organisation; the operator freezes and
returns it. The audit action names the change; the account id is the row's org and target.
"""

from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "6022ff0f98af"
down_revision: str | None = "36cfe98ef6c5"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

ACTIONS_WITHOUT_ACCOUNT_STATUS = (
    "'workspace_created', 'member_invited', 'invitation_revoked', 'member_joined', "
    "'role_changed', 'member_removed', 'member_left', 'settings_changed', 'domain_verified', "
    "'team_created', 'team_changed', 'team_deleted', 'project_created', 'project_changed', "
    "'project_deleted', 'access_changed', 'file_transferred', 'seats_changed', "
    "'owner_transferred', 'suspended', 'resumed', 'deletion_scheduled', 'deletion_cancelled'"
)
ACTIONS = (
    "'workspace_created', 'member_invited', 'invitation_revoked', 'member_joined', "
    "'role_changed', 'member_removed', 'member_left', 'settings_changed', 'domain_verified', "
    "'team_created', 'team_changed', 'team_deleted', 'project_created', 'project_changed', "
    "'project_deleted', 'access_changed', 'file_transferred', 'seats_changed', "
    "'owner_transferred', 'account_blocked', 'account_unblocked', 'suspended', 'resumed', "
    "'deletion_scheduled', 'deletion_cancelled'"
)


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Let the log record the operator's account block and unblock."""
    del scope
    op.drop_constraint(op.f("ck_org_audit_events_action_known"), "org_audit_events", type_="check")
    op.create_check_constraint(
        op.f("ck_org_audit_events_action_known"),
        "org_audit_events",
        f"action IN ({ACTIONS})",
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Refuse account block rows again; a database with them cannot downgrade."""
    del scope
    op.drop_constraint(op.f("ck_org_audit_events_action_known"), "org_audit_events", type_="check")
    op.create_check_constraint(
        op.f("ck_org_audit_events_action_known"),
        "org_audit_events",
        f"action IN ({ACTIONS_WITHOUT_ACCOUNT_STATUS})",
    )
