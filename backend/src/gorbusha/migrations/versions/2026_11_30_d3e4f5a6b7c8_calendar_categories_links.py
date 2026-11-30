"""Calendar categories, colours, priorities, platform links and reminders (G8.5 upgrade).

Events gain the fields a planner needs: an optional colour, a category with its own colour,
a priority, a real platform link by type and id, and any number of reminders. Categories and
reminders are account-scoped tables under the same isolation as the calendar itself.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    EVERY_HOME,
    MigrationScope,
    enable_company_isolation,
    grant_to_application,
    grant_to_sweeper,
    runs_in,
)

revision: str = "d3e4f5a6b7c8"
down_revision: str | None = "c2d3e4f5a6b7"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

CATEGORIES = "calendar_categories"
REMINDERS = "calendar_reminders"
DELIVERIES = "calendar_reminder_deliveries"
LINK_TYPES = "'meeting', 'task', 'order', 'supplier', 'store', 'user', 'note', 'event'"


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def _categories(scope: MigrationScope) -> None:
    """The account's own categories and their isolation."""
    op.create_table(
        CATEGORIES,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("color", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{CATEGORIES}")),
        sa.UniqueConstraint("account_id", "name", name=op.f(f"uq_{CATEGORIES}_name")),
        check(CATEGORIES, "length(name) BETWEEN 1 AND 120", "name_length"),
        check(CATEGORIES, "color ~ '^#[0-9A-Fa-f]{6}$'", "color_form"),
    )
    op.create_index(f"ix_{CATEGORIES}_account", CATEGORIES, ["account_id", "position"])
    enable_company_isolation(CATEGORIES, "account_id")
    grant_to_application(scope, CATEGORIES)
    grant_to_sweeper(CATEGORIES, ("SELECT",))


def _event_fields() -> None:
    """The planner fields and checks on an event."""
    op.add_column("calendar_events", sa.Column("color", sa.Text(), nullable=True))
    op.add_column("calendar_events", sa.Column("category_id", sa.Uuid(), nullable=True))
    op.add_column(
        "calendar_events",
        sa.Column("priority", sa.Text(), server_default="none", nullable=False),
    )
    op.add_column("calendar_events", sa.Column("linked_type", sa.Text(), nullable=True))
    op.add_column("calendar_events", sa.Column("linked_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_calendar_events_category_id_calendar_categories"),
        "calendar_events",
        CATEGORIES,
        ["category_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        op.f("ck_calendar_events_color_form"),
        "calendar_events",
        "color IS NULL OR color ~ '^#[0-9A-Fa-f]{6}$'",
    )
    op.create_check_constraint(
        op.f("ck_calendar_events_priority_known"),
        "calendar_events",
        "priority IN ('none', 'low', 'medium', 'high')",
    )
    op.create_check_constraint(
        op.f("ck_calendar_events_link_type_known"),
        "calendar_events",
        f"linked_type IS NULL OR linked_type IN ({LINK_TYPES})",
    )
    op.create_check_constraint(
        op.f("ck_calendar_events_link_pair"),
        "calendar_events",
        "(linked_type IS NULL) = (linked_id IS NULL)",
    )


def _reminders(scope: MigrationScope) -> None:
    """The reminders of an event and their isolation."""
    op.create_table(
        REMINDERS,
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("minutes_before", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("event_id", "minutes_before", name=op.f(f"pk_{REMINDERS}")),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["calendar_events.id"],
            name=op.f(f"fk_{REMINDERS}_event_id_calendar_events"),
            ondelete="CASCADE",
        ),
        check(REMINDERS, "minutes_before BETWEEN 0 AND 10080", "minutes_range"),
    )
    op.create_index(f"ix_{REMINDERS}_event", REMINDERS, ["event_id"])
    enable_company_isolation(REMINDERS, "account_id")
    grant_to_application(scope, REMINDERS)
    grant_to_sweeper(REMINDERS, ("SELECT",))


def _deliveries(scope: MigrationScope) -> None:
    """One reminder's delivery and its isolation."""
    op.create_table(
        DELIVERIES,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("occurrence_starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("minutes_before", sa.Integer(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{DELIVERIES}")),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["calendar_events.id"],
            name=op.f(f"fk_{DELIVERIES}_event_id_calendar_events"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "event_id",
            "occurrence_starts_at",
            "minutes_before",
            name=op.f(f"uq_{DELIVERIES}_once"),
        ),
    )
    op.create_index(
        f"ix_{DELIVERIES}_pending",
        DELIVERIES,
        ["account_id", "delivered_at", "due_at"],
    )
    enable_company_isolation(DELIVERIES, "account_id")
    grant_to_application(scope, DELIVERIES)
    grant_to_sweeper(DELIVERIES, ("SELECT",))


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Add the planner fields and their account-scoped tables."""
    _categories(scope)
    _event_fields()
    _reminders(scope)
    _deliveries(scope)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Remove the planner fields and their tables."""
    del scope
    op.drop_table(DELIVERIES)
    op.drop_table(REMINDERS)
    op.drop_constraint(op.f("ck_calendar_events_link_pair"), "calendar_events", type_="check")
    op.drop_constraint(op.f("ck_calendar_events_link_type_known"), "calendar_events", type_="check")
    op.drop_constraint(op.f("ck_calendar_events_priority_known"), "calendar_events", type_="check")
    op.drop_constraint(op.f("ck_calendar_events_color_form"), "calendar_events", type_="check")
    op.drop_constraint(
        op.f("fk_calendar_events_category_id_calendar_categories"),
        "calendar_events",
        type_="foreignkey",
    )
    op.drop_column("calendar_events", "linked_id")
    op.drop_column("calendar_events", "linked_type")
    op.drop_column("calendar_events", "priority")
    op.drop_column("calendar_events", "category_id")
    op.drop_column("calendar_events", "color")
    op.drop_index(f"ix_{CATEGORIES}_account", table_name=CATEGORIES)
    op.drop_table(CATEGORIES)
