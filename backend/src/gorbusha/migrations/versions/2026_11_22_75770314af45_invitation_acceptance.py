"""An invited person may read and accept their invitation before membership (G0.5c).

The invitation row belongs to an account the person does not belong to yet, so the
company policy hides it. This revision adds one narrow permissive policy for the address
the invitation names: the signed-in person reads, and marks accepted, only invitations to
their own verified e-mail. Everything else stays under the company policy.
"""

from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "75770314af45"
down_revision: str | None = "6662174de154"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

OWN_ADDRESS = "lower(email) = lower((SELECT u.email FROM users AS u WHERE u.id = app_user_id()))"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Let the invited address read and accept only its own pending invitation."""
    del scope
    op.execute(
        f"CREATE POLICY accept_own_invitation ON invitations FOR SELECT USING ({OWN_ADDRESS})"
    )
    op.execute(
        f"CREATE POLICY accept_own_invitation_update ON invitations FOR UPDATE "
        f"USING ({OWN_ADDRESS}) WITH CHECK ({OWN_ADDRESS})"
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Remove the acceptance policy."""
    del scope
    op.execute("DROP POLICY accept_own_invitation_update ON invitations")
    op.execute("DROP POLICY accept_own_invitation ON invitations")
