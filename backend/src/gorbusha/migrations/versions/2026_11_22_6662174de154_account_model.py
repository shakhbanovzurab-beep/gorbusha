"""Account model: supplier/store accounts, company profiles and job titles (G0.2).

Gorbusha turns a workspace into a supplier or a store account. The existing
`organizations` table gains the common company fields and a kind; the profile of each
kind lives beside it; a membership gains the job title that carries its permissions and
the owner flag. The workspace-era tables stay for the retained slices until G8, when
their sharing features are removed.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    EVERY_HOME,
    MigrationScope,
    enable_company_isolation,
    grant_to_application,
    runs_in,
)

revision: str = "6662174de154"
down_revision: str | None = "ef76607f9f9a"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

KINDS = "'supplier', 'store'"
STATUSES = "'pending', 'active', 'paused', 'frozen'"
JOB_TITLES = "'head', 'buyer', 'analyst', 'assistant'"
DIRECTORY_STATUSES = "'verified', 'new'"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the account fields, the profiles and the job titles."""
    add_account_columns()
    create_profiles(scope)
    add_membership_fields()
    add_invitation_field()


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Undo the account model in reverse order."""
    drop_invitation_field()
    drop_membership_fields()
    drop_profiles(scope)
    drop_account_columns()


def add_account_columns() -> None:
    """Common company fields on the account row."""
    op.add_column(
        "organizations", sa.Column("kind", sa.Text(), server_default="supplier", nullable=False)
    )
    op.add_column(
        "organizations", sa.Column("status", sa.Text(), server_default="active", nullable=False)
    )
    op.add_column(
        "organizations", sa.Column("legal_name", sa.Text(), server_default="", nullable=False)
    )
    op.add_column("organizations", sa.Column("city", sa.Text(), server_default="", nullable=False))
    op.add_column(
        "organizations", sa.Column("address", sa.Text(), server_default="", nullable=False)
    )
    op.add_column(
        "organizations", sa.Column("contact_name", sa.Text(), server_default="", nullable=False)
    )
    op.add_column("organizations", sa.Column("phone", sa.Text(), server_default="", nullable=False))
    op.add_column("organizations", sa.Column("email", sa.Text(), server_default="", nullable=False))
    op.add_column("organizations", sa.Column("since", sa.Date(), nullable=True))
    op.add_column("organizations", sa.Column("plan_id", sa.Uuid(), nullable=True))
    op.create_check_constraint(
        op.f("ck_organizations_kind_known"), "organizations", f"kind IN ({KINDS})"
    )
    op.create_check_constraint(
        op.f("ck_organizations_status_known"), "organizations", f"status IN ({STATUSES})"
    )
    op.create_check_constraint(
        op.f("ck_organizations_legal_name_length"),
        "organizations",
        "length(legal_name) BETWEEN 0 AND 200",
    )
    op.create_check_constraint(
        op.f("ck_organizations_city_length"), "organizations", "length(city) <= 120"
    )
    op.create_check_constraint(
        op.f("ck_organizations_address_length"), "organizations", "length(address) <= 300"
    )
    op.create_check_constraint(
        op.f("ck_organizations_contact_name_length"),
        "organizations",
        "length(contact_name) <= 120",
    )
    op.create_check_constraint(
        op.f("ck_organizations_phone_length"), "organizations", "length(phone) <= 40"
    )
    op.create_check_constraint(
        op.f("ck_organizations_email_length"), "organizations", "length(email) <= 254"
    )


def drop_account_columns() -> None:
    """Remove the account fields."""
    for name in (
        "ck_organizations_email_length",
        "ck_organizations_phone_length",
        "ck_organizations_contact_name_length",
        "ck_organizations_address_length",
        "ck_organizations_city_length",
        "ck_organizations_legal_name_length",
        "ck_organizations_status_known",
        "ck_organizations_kind_known",
    ):
        op.drop_constraint(op.f(name), "organizations", type_="check")
    for column in (
        "plan_id",
        "since",
        "email",
        "phone",
        "contact_name",
        "address",
        "city",
        "legal_name",
        "status",
        "kind",
    ):
        op.drop_column("organizations", column)


def create_profiles(scope: MigrationScope) -> None:
    """The supplier and store profiles, one row per account of that kind."""
    op.create_table(
        "supplier_profiles",
        sa.Column("specialization", sa.Text(), server_default="", nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("rating", sa.Numeric(2, 1), server_default="0", nullable=False),
        sa.Column("delivery_days", sa.Integer(), server_default="0", nullable=False),
        sa.Column("min_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "tags",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("directory_status", sa.Text(), server_default="new", nullable=False),
        sa.Column(
            "org_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.CheckConstraint(
            "length(specialization) <= 120", name=op.f("ck_supplier_profiles_specialization")
        ),
        sa.CheckConstraint(
            "length(description) <= 1000", name=op.f("ck_supplier_profiles_description")
        ),
        sa.CheckConstraint("rating BETWEEN 0 AND 5", name=op.f("ck_supplier_profiles_rating")),
        sa.CheckConstraint(
            "delivery_days BETWEEN 0 AND 365", name=op.f("ck_supplier_profiles_delivery_days")
        ),
        sa.CheckConstraint("min_order >= 0", name=op.f("ck_supplier_profiles_min_order")),
        sa.CheckConstraint(
            f"directory_status IN ({DIRECTORY_STATUSES})",
            name=op.f("ck_supplier_profiles_directory_status"),
        ),
    )
    op.create_table(
        "store_profiles",
        sa.Column("profile", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "org_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.CheckConstraint("length(profile) <= 300", name=op.f("ck_store_profiles_profile")),
    )
    enable_company_isolation("supplier_profiles")
    enable_company_isolation("store_profiles")
    grant_to_application(scope, "supplier_profiles", APPLICATION_WRITES)
    grant_to_application(scope, "store_profiles", APPLICATION_WRITES)


def drop_profiles(scope: MigrationScope) -> None:
    """Remove the profiles."""
    del scope
    op.drop_table("store_profiles")
    op.drop_table("supplier_profiles")


def add_membership_fields() -> None:
    """Job titles and the owner flag, backfilled from the workspace role."""
    op.add_column(
        "memberships", sa.Column("job_title", sa.Text(), server_default="buyer", nullable=False)
    )
    op.add_column(
        "memberships",
        sa.Column(
            "is_owner",
            sa.Boolean(),
            sa.Computed("role = 'owner'::text", persisted=True),
            nullable=False,
        ),
    )
    op.execute(
        "UPDATE memberships SET "
        "job_title = CASE role "
        "WHEN 'owner' THEN 'head' WHEN 'admin' THEN 'head' "
        "WHEN 'member' THEN 'buyer' ELSE 'assistant' END"
    )
    op.create_check_constraint(
        op.f("ck_memberships_job_title_known"), "memberships", f"job_title IN ({JOB_TITLES})"
    )


def drop_membership_fields() -> None:
    """Remove the job title and the owner flag."""
    op.drop_constraint(op.f("ck_memberships_job_title_known"), "memberships", type_="check")
    op.drop_column("memberships", "is_owner")
    op.drop_column("memberships", "job_title")


def add_invitation_field() -> None:
    """An invitation names the job title the person joins with."""
    op.add_column(
        "invitations", sa.Column("job_title", sa.Text(), server_default="buyer", nullable=False)
    )
    op.execute(
        "UPDATE invitations SET job_title = CASE role WHEN 'admin' THEN 'head' ELSE 'buyer' END"
    )
    op.create_check_constraint(
        op.f("ck_invitations_job_title_known"), "invitations", f"job_title IN ({JOB_TITLES})"
    )


def drop_invitation_field() -> None:
    """Remove the invitation's job title."""
    op.drop_constraint(op.f("ck_invitations_job_title_known"), "invitations", type_="check")
    op.drop_column("invitations", "job_title")
