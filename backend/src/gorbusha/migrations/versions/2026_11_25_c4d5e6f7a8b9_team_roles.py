"""One salesperson job title in a supplier's or a store's team (owner's decision, 2026-11-25).

A marketplace account is run by its head and worked by salespeople: the analyst, assistant
and buyer titles are gone. Existing members keep their access and become salespeople.
"""

from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "c4d5e6f7a8b9"
down_revision: str | tuple[str, str] | None = ("b7c8d9e0f1a2", "b2c3d4e5f6a7")
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

OLD_TITLES = "'head', 'buyer', 'analyst', 'assistant'"
NEW_TITLES = "'head', 'sales'"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Merge the three non-head titles into `sales` and tighten both checks."""
    del scope
    for table in ("memberships", "invitations"):
        op.drop_constraint(op.f(f"ck_{table}_job_title_known"), table, type_="check")
    op.execute(
        "UPDATE memberships SET job_title = 'sales' "
        "WHERE job_title IN ('buyer', 'analyst', 'assistant')"
    )
    op.execute(
        "UPDATE invitations SET job_title = 'sales' "
        "WHERE job_title IN ('buyer', 'analyst', 'assistant')"
    )
    for table in ("memberships", "invitations"):
        op.alter_column(table, "job_title", server_default="sales")
        op.create_check_constraint(
            op.f(f"ck_{table}_job_title_known"), table, f"job_title IN ({NEW_TITLES})"
        )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Undo: every salesperson becomes a buyer again; analyst and assistant cannot return."""
    del scope
    for table in ("memberships", "invitations"):
        op.drop_constraint(op.f(f"ck_{table}_job_title_known"), table, type_="check")
    op.execute("UPDATE memberships SET job_title = 'buyer' WHERE job_title = 'sales'")
    op.execute("UPDATE invitations SET job_title = 'buyer' WHERE job_title = 'sales'")
    for table in ("memberships", "invitations"):
        op.alter_column(table, "job_title", server_default="buyer")
        op.create_check_constraint(
            op.f(f"ck_{table}_job_title_known"), table, f"job_title IN ({OLD_TITLES})"
        )
