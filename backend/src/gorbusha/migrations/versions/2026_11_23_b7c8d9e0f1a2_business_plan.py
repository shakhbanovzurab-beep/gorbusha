"""The Business plan: the single paid tariff for the supplier and store systems.

The owner's decision (2026-11-23): the pricing page sells one tariff, “Business”, at
5 000 ₽ a month, and shows no feature lines on its card. The Free plan stays the
fallback everyone drops to (BL-D2) and is not part of the offer.
"""

from uuid import UUID

import sqlalchemy as sa
from alembic import op
from sqlalchemy import TableClause
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import MigrationScope, runs_in
from gorbusha.core.kernel.homes import Home

revision: str = "b7c8d9e0f1a2"
down_revision: str | None = "1a2b3c4d5e6f"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = (Home.EU,)

BUSINESS_PLAN_ID = UUID("0199f2a0-0000-7000-8000-000000000002")
BUSINESS_SLUG = "business"

CAPABILITIES = (
    "shared_workspace",
    "member_management",
    "centralized_billing",
    "sso",
    "admin_controls",
    "priority_support",
    "usage_analytics",
    "frontier_models",
)


def tariff_table() -> TableClause:
    """The catalogue's columns this seed writes; the rest take their server defaults."""
    return sa.table(
        "tariffs",
        sa.column("id", sa.Uuid()),
        sa.column("slug", sa.Text()),
        sa.column("name", sa.Text()),
        sa.column("description", sa.Text()),
        sa.column("audience", sa.Text()),
        sa.column("seats_min", sa.Integer()),
        sa.column("seats_max", sa.Integer()),
        sa.column("custom_pricing", sa.Boolean()),
        sa.column("price_month_rub", sa.BigInteger()),
        sa.column("price_month_usd", sa.BigInteger()),
        sa.column("price_month_eur", sa.BigInteger()),
        sa.column("price_year_rub", sa.BigInteger()),
        sa.column("price_year_usd", sa.BigInteger()),
        sa.column("price_year_eur", sa.BigInteger()),
        sa.column("meeting_minutes_per_month", sa.Integer()),
        sa.column("file_manager_gb", sa.Integer()),
        sa.column("knowledge_base_mb", sa.Integer()),
        sa.column("weekly_standard_tokens", sa.BigInteger()),
        sa.column("weekly_frontier_tokens", sa.BigInteger()),
        sa.column("daily_standard_tokens", sa.BigInteger()),
        sa.column("capabilities", postgresql.ARRAY(sa.Text())),
        sa.column("features", postgresql.ARRAY(sa.Text())),
        sa.column("is_active", sa.Boolean()),
        sa.column("is_featured", sa.Boolean()),
        sa.column("sort_order", sa.Integer()),
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the Business plan unless a catalogue already holds it."""
    del scope
    tariffs = tariff_table()
    op.get_bind().execute(
        postgresql.insert(tariffs)
        .values(
            id=BUSINESS_PLAN_ID,
            slug=BUSINESS_SLUG,
            name="Бизнес",
            description="",
            audience="enterprise",
            seats_min=None,
            seats_max=None,
            custom_pricing=False,
            # 5 000 ₽ a month; about $55 and €50.
            price_month_rub=500_000,
            price_month_usd=5_500,
            price_month_eur=5_000,
            price_year_rub=6_000_000,
            price_year_usd=66_000,
            price_year_eur=60_000,
            meeting_minutes_per_month=None,
            file_manager_gb=100,
            knowledge_base_mb=0,
            weekly_standard_tokens=None,
            weekly_frontier_tokens=None,
            daily_standard_tokens=None,
            capabilities=list(CAPABILITIES),
            features=[],
            is_active=True,
            is_featured=True,
            sort_order=10,
        )
        .on_conflict_do_nothing(index_elements=["slug"]),
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Undo: remove the Business plan by its slug."""
    del scope
    op.get_bind().execute(
        sa.text("DELETE FROM tariffs WHERE slug = :slug"), {"slug": BUSINESS_SLUG}
    )
