"""The INN of an individual entrepreneur: 12 digits beside the legal entity's 10 (G11.2).

An entrepreneur registers a supplier or a store like a company. The same INN columns now
accept both lengths; the check digits are validated by the domain, not by the database.
"""

from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "f1a2b3c4d5e6"
down_revision: str | tuple[str, str] | None = ("e0f1a2b3c4d5", "d9e0f1a2b3c4")
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

TABLES = ("organizations", "pending_registrations")


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Accept a 10- or 12-digit INN on the account and its pending form."""
    del scope
    for table in TABLES:
        op.drop_constraint(f"ck_{table}_inn_length", table, type_="check")
        op.create_check_constraint(f"ck_{table}_inn_length", table, "length(inn) IN (0, 10, 12)")


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Return the columns to legal entities' 10 digits."""
    del scope
    for table in TABLES:
        op.drop_constraint(f"ck_{table}_inn_length", table, type_="check")
        op.create_check_constraint(
            f"ck_{table}_inn_length", table, "length(inn) = 0 OR length(inn) = 10"
        )
