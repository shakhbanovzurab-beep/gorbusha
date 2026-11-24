"""Aliases and match evidence for the fuzzy catalogue matcher (G1.2)."""

from typing import Any

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    EVERY_HOME,
    MigrationScope,
    disable_company_isolation,
    enable_company_isolation,
    grant_to_application,
    grant_to_sweeper,
    revoke_from_application,
    revoke_from_sweeper,
    runs_in,
)

revision: str = "b1c2d3e4f5a6"
down_revision: str | None = "a9b8c7d6e5f4"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME


def moment(name: str) -> sa.Column[Any]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the alias table and the offer's match evidence."""
    op.create_table(
        "catalog_product_aliases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("normalized", sa.Text(), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=False),
        moment("created_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_product_aliases")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["catalog_products.id"],
            name=op.f("fk_catalog_product_aliases_product_id_catalog_products"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("org_id", "normalized", name=op.f("uq_catalog_aliases_org_normalized")),
        sa.CheckConstraint(
            "length(name) BETWEEN 1 AND 300", name=op.f("ck_catalog_product_aliases_name_length")
        ),
        sa.CheckConstraint(
            "length(normalized) BETWEEN 1 AND 400",
            name=op.f("ck_catalog_product_aliases_normalized_length"),
        ),
        sa.CheckConstraint(
            "length(method) <= 20", name=op.f("ck_catalog_product_aliases_method_length")
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name=op.f("ck_catalog_product_aliases_confidence_range"),
        ),
    )
    op.create_index(
        "ix_catalog_aliases_org_product",
        "catalog_product_aliases",
        ["org_id", "product_id"],
    )
    enable_company_isolation("catalog_product_aliases")
    grant_to_application(scope, "catalog_product_aliases", APPLICATION_WRITES)
    grant_to_sweeper("catalog_product_aliases", ("SELECT",))

    op.add_column("product_offers", sa.Column("source_name", sa.Text(), nullable=True))
    op.add_column("product_offers", sa.Column("match_method", sa.Text(), nullable=True))
    op.add_column("product_offers", sa.Column("match_confidence", sa.Numeric(5, 4), nullable=True))
    op.create_check_constraint(
        "ck_product_offers_match_method_length",
        "product_offers",
        "match_method IS NULL OR length(match_method) <= 20",
    )
    op.create_check_constraint(
        "ck_product_offers_match_confidence_range",
        "product_offers",
        "match_confidence IS NULL OR (match_confidence >= 0 AND match_confidence <= 1)",
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the evidence and the aliases."""
    op.drop_constraint("ck_product_offers_match_confidence_range", "product_offers", type_="check")
    op.drop_constraint("ck_product_offers_match_method_length", "product_offers", type_="check")
    op.drop_column("product_offers", "match_confidence")
    op.drop_column("product_offers", "match_method")
    op.drop_column("product_offers", "source_name")
    revoke_from_sweeper("catalog_product_aliases")
    revoke_from_application(scope, "catalog_product_aliases")
    disable_company_isolation("catalog_product_aliases")
    op.drop_index("ix_catalog_aliases_org_product", table_name="catalog_product_aliases")
    op.drop_table("catalog_product_aliases")
