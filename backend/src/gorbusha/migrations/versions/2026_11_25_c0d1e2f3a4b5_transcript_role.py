"""The operator chooses the meeting transcription model (owner's decision, 2026-11-25).

The model is a platform role, not a person's Studio choice: every meeting's recording is
transcribed by it. Scribe v2 is listed and made the default; the admin's AI models screen
can replace it.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope, runs_in
from gorbusha.core.kernel.homes import Home

revision: str = "c0d1e2f3a4b5"
down_revision: str | tuple[str, str] | None = "f7a8b9c0d1e2"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = (Home.EU,)

ROLES = "'leo', 'live_answers', 'screenshots', 'code', 'system_design', 'notes', 'transcript'"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Let the transcript role exist and seed the Scribe transcription model."""
    del scope
    op.drop_constraint(op.f("ck_model_defaults_role_known"), "model_defaults", type_="check")
    op.create_check_constraint(
        op.f("ck_model_defaults_role_known"), "model_defaults", f"role IN ({ROLES})"
    )
    op.execute(
        sa.text(
            """
            INSERT INTO models_registry
                (id, openrouter_id, name, maker, context_length, max_output_tokens,
                 capabilities, supports_temperature, supports_reasoning, tier, enabled)
            VALUES
                ('elevenlabs-scribe-v2', 'elevenlabs/scribe-v2', 'ElevenLabs Scribe v2',
                 'ElevenLabs', 0, 0, ARRAY['text']::text[], false, false, 'standard', true)
            ON CONFLICT (openrouter_id) DO NOTHING
            """
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO model_defaults (role, model_id)
            SELECT 'transcript', id FROM models_registry
            WHERE openrouter_id = 'elevenlabs/scribe-v2'
            ON CONFLICT (role) DO NOTHING
            """
        )
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Remove the transcript default and the model, then the role."""
    del scope
    op.execute(sa.text("DELETE FROM model_defaults WHERE role = 'transcript'"))
    op.execute(
        sa.text(
            "DELETE FROM models_registry WHERE openrouter_id = 'elevenlabs/scribe-v2' "
            "AND NOT EXISTS (SELECT 1 FROM model_defaults WHERE model_id = models_registry.id)"
        )
    )
    op.drop_constraint(op.f("ck_model_defaults_role_known"), "model_defaults", type_="check")
    op.create_check_constraint(
        op.f("ck_model_defaults_role_known"),
        "model_defaults",
        "role IN ('leo', 'live_answers', 'screenshots', 'code', 'system_design', 'notes')",
    )
