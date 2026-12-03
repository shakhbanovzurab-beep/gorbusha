"""The showcase assistant's cost rows: the platform account `shop_assistant` (every home).

Shop_bot step G0.1 added the public assistant and made the platform pay its calls, but the
check on `provider_costs` still named only the four accounts before it, so the first answer
failed when its cost was written.
"""

from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "f9a0b1c2d3e4"
down_revision: str | None = "b8c9d0e1f2a3"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

NAME = "ck_provider_costs_platform_account_known"
ACCOUNTS = (
    "platform_account IN "
    "('landing_demo', 'help_assistant', 'admin_assistant', 'shop_assistant', 'system')"
)
FORMER_ACCOUNTS = (
    "platform_account IN ('landing_demo', 'help_assistant', 'admin_assistant', 'system')"
)


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Admit the showcase assistant as a platform account of cost rows."""
    del scope
    op.drop_constraint(op.f(NAME), "provider_costs", type_="check")
    op.create_check_constraint(op.f(NAME), "provider_costs", ACCOUNTS)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Return to the former accounts; refused while such rows exist, which are kept 5 years."""
    del scope
    op.drop_constraint(op.f(NAME), "provider_costs", type_="check")
    op.create_check_constraint(op.f(NAME), "provider_costs", FORMER_ACCOUNTS)
