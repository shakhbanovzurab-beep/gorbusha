"""The model that reads uploaded price lists, and the platform account that pays it (2026-12-12).

The owner asked for price lists that any supplier or store sends to be read correctly, with a
model where the deterministic reader is unsure. The model is a platform role, `price_import`,
set by the operator on Admin > AI models like the transcription model: DeepSeek V4 Flash by
default and GLM 5.3 Flash as its fallback, both with zero-retention endpoints on OpenRouter.
Its calls are paid by the platform account `price_import`, so the spend screen shows them as
their own line.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "cf6e17e3247f"
down_revision: str | None = "40b05e666c06"
branch_labels: str | None = None
depends_on: str | None = None

ROLE_CHECK = "ck_model_defaults_role_known"
ROLES = (
    "'leo', 'live_answers', 'screenshots', 'code', 'system_design', 'notes', 'transcript', "
    "'price_import'"
)
FORMER_ROLES = (
    "'leo', 'live_answers', 'screenshots', 'code', 'system_design', 'notes', 'transcript'"
)
ACCOUNT_CHECK = "ck_provider_costs_platform_account_known"
ACCOUNTS = (
    "platform_account IN ('landing_demo', 'help_assistant', 'admin_assistant', "
    "'shop_assistant', 'price_import', 'system')"
)
FORMER_ACCOUNTS = (
    "platform_account IN ('landing_demo', 'help_assistant', 'admin_assistant', "
    "'shop_assistant', 'system')"
)
# Цены и пределы — со страницы моделей OpenRouter на 2026-12-12.
SEEDED = (
    ("deepseek-deepseek-v4-flash", "deepseek/deepseek-v4-flash", "DeepSeek V4 Flash",
     "DeepSeek", 1048576, 393216),
    ("z-ai-glm-5-3-flash", "z-ai/glm-5.3-flash", "GLM 5.3 Flash", "Z.ai", 1048576, 131072),
)  # fmt: skip


def upgrade(scope: MigrationScope) -> None:
    """Admit the role and the account, list both models and make them the role's default."""
    del scope
    op.drop_constraint(op.f(ROLE_CHECK), "model_defaults", type_="check")
    op.create_check_constraint(op.f(ROLE_CHECK), "model_defaults", f"role IN ({ROLES})")
    op.drop_constraint(op.f(ACCOUNT_CHECK), "provider_costs", type_="check")
    op.create_check_constraint(op.f(ACCOUNT_CHECK), "provider_costs", ACCOUNTS)
    for model_id, openrouter_id, name, maker, context, output in SEEDED:
        op.execute(
            sa.text(
                """
                INSERT INTO models_registry
                    (id, openrouter_id, name, maker, context_length, max_output_tokens,
                     capabilities, supports_temperature, supports_reasoning, tier, enabled)
                VALUES (:id, :openrouter_id, :name, :maker, :context, :output,
                        ARRAY['text']::text[], true, true, 'standard', true)
                ON CONFLICT (openrouter_id) DO NOTHING
                """
            ).bindparams(
                id=model_id,
                openrouter_id=openrouter_id,
                name=name,
                maker=maker,
                context=context,
                output=output,
            )
        )
    op.execute(
        sa.text(
            """
            INSERT INTO model_defaults (role, model_id, fallback_model_id)
            SELECT 'price_import', main.id, spare.id
            FROM models_registry AS main, models_registry AS spare
            WHERE main.openrouter_id = 'z-ai/glm-5.3-flash'
              AND spare.openrouter_id = 'deepseek/deepseek-v4-flash'
            ON CONFLICT (role) DO NOTHING
            """
        )
    )


def downgrade(scope: MigrationScope) -> None:
    """Remove the role's default and the seeded models no role uses, then both checks' values.

    Refused while cost rows of the account exist; they are kept five years.
    """
    del scope
    op.execute(sa.text("DELETE FROM model_defaults WHERE role = 'price_import'"))
    for model_id, *_ in SEEDED:
        op.execute(
            sa.text(
                "DELETE FROM models_registry WHERE id = :id AND NOT EXISTS ("
                "SELECT 1 FROM model_defaults WHERE model_id = :id OR fallback_model_id = :id)"
            ).bindparams(id=model_id)
        )
    op.drop_constraint(op.f(ACCOUNT_CHECK), "provider_costs", type_="check")
    op.create_check_constraint(op.f(ACCOUNT_CHECK), "provider_costs", FORMER_ACCOUNTS)
    op.drop_constraint(op.f(ROLE_CHECK), "model_defaults", type_="check")
    op.create_check_constraint(op.f(ROLE_CHECK), "model_defaults", f"role IN ({FORMER_ROLES})")
