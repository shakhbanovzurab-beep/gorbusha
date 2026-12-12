"""The temperature the operator sets for Leo's model (Admin > AI models, 2026-12-12).

`model_defaults.temperature` holds the sampling temperature of a role whose call settings are
the platform's — Leo's alone so far; NULL is the built-in one. A role's other defaults keep
their rows unchanged.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "40b05e666c06"
down_revision: str | None = "c0a1b2c3d4e5"
branch_labels: str | None = None
depends_on: str | None = None

TUNED = "ck_model_defaults_temperature_tuned"


def upgrade(scope: MigrationScope) -> None:
    """Add the nullable temperature, bounded and only Leo's."""
    del scope
    op.add_column("model_defaults", sa.Column("temperature", sa.Numeric(3, 2), nullable=True))
    op.create_check_constraint(
        op.f(TUNED),
        "model_defaults",
        "temperature IS NULL OR (role = 'leo' AND temperature BETWEEN 0 AND 2)",
    )


def downgrade(scope: MigrationScope) -> None:
    """Drop the temperature: Leo answers with the built-in one again."""
    del scope
    op.drop_constraint(op.f(TUNED), "model_defaults", type_="check")
    op.drop_column("model_defaults", "temperature")
