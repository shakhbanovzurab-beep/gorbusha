"""Legal-entity registration: company details on the account and its pending form (G11.2).

The registration names the company's INN and the fields DaData resolves from it. The
account keeps the registry numbers; the pending form carries the same facts until the
email code is confirmed and the account is written.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "d9e0f1a2b3c4"
down_revision: str | None = "c8d9e0f1a2b3"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

COMPANY_FIELDS = ("inn", "kpp", "ogrn")
PENDING_FIELDS = (
    "account_kind",
    "inn",
    "company_name",
    "legal_name",
    "kpp",
    "ogrn",
    "company_address",
    "company_city",
    "company_phone",
)


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the registry numbers and the pending company fields."""
    del scope
    for name in COMPANY_FIELDS:
        op.add_column(
            "organizations", sa.Column(name, sa.Text(), server_default="", nullable=False)
        )
    op.create_check_constraint(
        "ck_organizations_inn_length", "organizations", "length(inn) = 0 OR length(inn) = 10"
    )
    op.create_check_constraint(
        "ck_organizations_kpp_length", "organizations", "length(kpp) = 0 OR length(kpp) = 9"
    )
    op.create_check_constraint(
        "ck_organizations_ogrn_length",
        "organizations",
        "length(ogrn) = 0 OR length(ogrn) IN (13, 15)",
    )
    for name in PENDING_FIELDS:
        default = "supplier" if name == "account_kind" else ""
        op.add_column(
            "pending_registrations",
            sa.Column(name, sa.Text(), server_default=default, nullable=False),
        )
    op.create_check_constraint(
        "ck_pending_registrations_account_kind",
        "pending_registrations",
        "account_kind IN ('supplier', 'store')",
    )
    op.create_check_constraint(
        "ck_pending_registrations_inn_length",
        "pending_registrations",
        "length(inn) = 0 OR length(inn) = 10",
    )
    op.create_check_constraint(
        "ck_pending_registrations_company_name_length",
        "pending_registrations",
        "length(company_name) <= 60",
    )
    op.create_check_constraint(
        "ck_pending_registrations_legal_name_length",
        "pending_registrations",
        "length(legal_name) <= 200",
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Remove the pending fields, the checks and the registry numbers."""
    del scope
    for name in (
        "ck_pending_registrations_legal_name_length",
        "ck_pending_registrations_company_name_length",
        "ck_pending_registrations_inn_length",
        "ck_pending_registrations_account_kind",
    ):
        op.drop_constraint(name, "pending_registrations", type_="check")
    for name in reversed(PENDING_FIELDS):
        op.drop_column("pending_registrations", name)
    for name in (
        "ck_organizations_ogrn_length",
        "ck_organizations_kpp_length",
        "ck_organizations_inn_length",
    ):
        op.drop_constraint(name, "organizations", type_="check")
    for name in reversed(COMPANY_FIELDS):
        op.drop_column("organizations", name)
