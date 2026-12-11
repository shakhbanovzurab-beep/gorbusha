"""No data homes: the home identity and every `home` column go (ADR 0094).

With one database nothing names a home any more: the singleton that told a process which
home it reached, the directory's and the company domains' home of an account, a payment's
home, the home of an admin action's target and the home in the key of Leo's reliability
counts. Each column held `eu` only; the downgrade restores them with that value.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    MigrationScope,
    grant_to_application,
    revoke_from_application,
)

revision: str = "z7c8d9e0f1a2"
down_revision: str | None = "z6b7c8d9e0f1"
branch_labels: str | None = None
depends_on: str | None = None

KNOWN = "IN ('ru', 'eu')"
# Таблица, колонка и имя её проверки (None — проверки не было).
HOME_COLUMNS: tuple[tuple[str, str, str | None], ...] = (
    ("directory_entries", "home", "home_known"),
    ("directory_domains", "home", "home_known"),
    ("payment_transactions", "home", None),
    ("operator_audit_events", "target_home", "target_home_known"),
)
RELIABILITY = "decision_reliability"
RELIABILITY_KEY = ("day", "point", "version", "revision", "shadow", "band", "language", "source")


def upgrade(scope: MigrationScope) -> None:
    """Drop the home identity and the home columns; rebuild the reliability key without it."""
    revoke_from_application(scope, "home_identity")
    op.drop_table("home_identity")
    for table, column, check in HOME_COLUMNS:
        if check is not None:
            op.drop_constraint(op.f(f"ck_{table}_{check}"), table, type_="check")
        op.drop_column(table, column)
    op.drop_constraint(op.f(f"pk_{RELIABILITY}"), RELIABILITY, type_="primary")
    op.drop_constraint(op.f(f"ck_{RELIABILITY}_home_known"), RELIABILITY, type_="check")
    op.drop_column(RELIABILITY, "home")
    op.create_primary_key(op.f(f"pk_{RELIABILITY}"), RELIABILITY, list(RELIABILITY_KEY))


def downgrade(scope: MigrationScope) -> None:
    """Restore the columns with `eu`, the reliability key with home and the home identity."""
    op.drop_constraint(op.f(f"pk_{RELIABILITY}"), RELIABILITY, type_="primary")
    add_home(RELIABILITY, "home", "home_known")
    op.create_primary_key(
        op.f(f"pk_{RELIABILITY}"), RELIABILITY, ["day", "home", *RELIABILITY_KEY[1:]]
    )
    for table, column, check in reversed(HOME_COLUMNS):
        add_home(table, column, check)
    home_identity = op.create_table(
        "home_identity",
        sa.Column("singleton", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("home", sa.Text(), nullable=False),
        sa.CheckConstraint("singleton", name=op.f("ck_home_identity_singleton")),
        sa.CheckConstraint(f"home {KNOWN}", name=op.f("ck_home_identity_known_home")),
        sa.PrimaryKeyConstraint("singleton", name=op.f("pk_home_identity")),
    )
    op.bulk_insert(home_identity, [{"home": "eu"}])
    grant_to_application(scope, "home_identity", ("SELECT",))


def add_home(table: str, column: str, check: str | None) -> None:
    """Add the column back, filled with `eu`, and its check when it had one."""
    op.add_column(table, sa.Column(column, sa.Text(), server_default="eu", nullable=False))
    op.alter_column(table, column, server_default=None)
    if check is not None:
        op.create_check_constraint(op.f(f"ck_{table}_{check}"), table, f"{column} {KNOWN}")
