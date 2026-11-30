"""Notes record the voices only; the video recording is the person's own action (owner's rule).

The room's composite MP4 is the “record the meeting” feature: it starts when the owner asks for
it, never on a participant's arrival. Leo's notes need the voices alone, and those are the
per-microphone channels recorded since the channel-diarization change. A recording row now
says whether it carries the composite video and when it was published to Notes.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "e3f4a5b6c7d8"
down_revision: str | tuple[str, str] | None = "b9c0d1e2f3a4"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Mark whether a recording has the composite video, and when it was published."""
    del scope
    op.add_column(
        "room_recordings",
        sa.Column("video", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column(
        "room_recordings",
        sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Записи, ставшие файлами до этого, уже опубликованы: повторно их не объявляем.
    op.execute(sa.text("UPDATE room_recordings SET ready_at = ended_at WHERE file_id IS NOT NULL"))


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Forget the two columns; the recording and its file stay."""
    del scope
    op.drop_column("room_recordings", "ready_at")
    op.drop_column("room_recordings", "video")
