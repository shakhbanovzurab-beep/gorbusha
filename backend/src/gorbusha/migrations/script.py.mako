"""${message}"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = ${repr(up_revision)}
down_revision: str | None = ${repr(down_revision)}
branch_labels: str | None = ${repr(branch_labels)}
depends_on: str | None = ${repr(depends_on)}


def upgrade(scope: MigrationScope) -> None:
    """${message}."""
    ${upgrades if upgrades else "raise NotImplementedError"}


def downgrade(scope: MigrationScope) -> None:
    """Undo: ${message}."""
    ${downgrades if downgrades else "raise NotImplementedError"}
