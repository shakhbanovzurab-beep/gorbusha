"""Speaker diarization by audio channel, not by voice (owner's rule, 2026-11-25).

A room's recording keeps the composite file for people to watch, and every microphone track
is recorded as its own channel. Meetings stores those channels on the recording's row; Notes
copies the ready ones onto its run and transcribes each channel as one speaker. No model
guesses who spoke from the mixed audio.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "b9c0d1e2f3a4"
down_revision: str | tuple[str, str] | None = "c0d1e2f3a4b5"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Keep the recording's channels and the run's copy of them."""
    del scope
    op.add_column(
        "room_recordings",
        sa.Column("egress_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "room_recordings",
        sa.Column(
            "channels",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_room_recordings_channels_list"),
        "room_recordings",
        "jsonb_typeof(channels) = 'array'",
    )
    op.add_column(
        "meeting_processing_runs",
        sa.Column(
            "channels",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_meeting_processing_runs_channels_list"),
        "meeting_processing_runs",
        "jsonb_typeof(channels) = 'array'",
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Forget the channels; the composite recording and its notes stay."""
    del scope
    op.drop_constraint(
        op.f("ck_meeting_processing_runs_channels_list"),
        "meeting_processing_runs",
        type_="check",
    )
    op.drop_column("meeting_processing_runs", "channels")
    op.drop_constraint(op.f("ck_room_recordings_channels_list"), "room_recordings", type_="check")
    op.drop_column("room_recordings", "channels")
    op.drop_column("room_recordings", "egress_started_at")
