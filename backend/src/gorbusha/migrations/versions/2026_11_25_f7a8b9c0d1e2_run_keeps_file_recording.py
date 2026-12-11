"""A notes run may point at a recording that already belongs to Files (meetings transcription).

A meeting's egress writes the recording straight into the owner's File Manager key; the
notes run that transcribes it must not delete that object when the notes meeting goes.
`keep_audio` says the key is not a transient object of the run.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "f7a8b9c0d1e2"
down_revision: str | tuple[str, str] | None = "e6f7a8b9c0d1"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade(scope: MigrationScope) -> None:
    """Keep a recording adopted from Files while its notes run lives."""
    del scope
    op.add_column(
        "meeting_processing_runs",
        sa.Column("keep_audio", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade(scope: MigrationScope) -> None:
    """The run owns every key it points at again."""
    del scope
    op.drop_column("meeting_processing_runs", "keep_audio")
