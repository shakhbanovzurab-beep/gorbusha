"""Drafts, orders, items, events and reservations (G2.1).

A store's draft is private to the store; a sent order is one row both sides read: the store
through `org_id`, the supplier through `supplier_org_id`. The catalogue gains
`reserved_stock` so a reservation survives an import that overwrites `stock`.
"""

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
    run_ddl,
    runs_in,
)

revision: str = "c1a2b3d4e5f6"
down_revision: str | None = "ab12cd34ef56"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

STATUSES = "'sent', 'processing', 'packed', 'shipped', 'delivered', 'cancelled'"
DRAFT_STATUSES = "'open', 'split'"
DELIVERY = "'pickup', 'courier', 'transport'"
PAYMENT = "'pending', 'paid'"
ACTOR_SIDES = "'store', 'supplier', 'system'"
RESERVATION_STATES = "'held', 'consumed', 'released'"
SUPPLIER_POLICY = "supplier_order_access"
SUPPLIER_READ = (
    "supplier_org_id = (SELECT app_org_id()) "
    "OR supplier_org_id = ANY ((SELECT app_member_org_ids())::uuid[])"
)
SUPPLIER_WRITE = "supplier_org_id = (SELECT app_org_id())"
CREATE_SUPPLIER_POLICY = (
    f"CREATE POLICY %(policy)s ON %(table)s USING ({SUPPLIER_READ}) WITH CHECK ({SUPPLIER_WRITE})"
)
DROP_POLICY = "DROP POLICY %(policy)s ON %(table)s"
GRANT_SEQUENCE = "GRANT USAGE, SELECT ON SEQUENCE %(sequence)s TO %(role)s"
TABLES = (
    "order_drafts",
    "order_draft_items",
    "orders",
    "order_items",
    "order_events",
    "order_reservations",
)
SHARED_TABLES = ("orders", "order_items", "order_events", "order_reservations")


def check(table: str, sql: str, name: str) -> sa.CheckConstraint:
    """A check constraint named by the project's convention."""
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def moment(name: str, *, default_now: bool = False, nullable: bool = False) -> sa.Column[Any]:
    """A timestamp with a time zone."""
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default_now else None,
        nullable=nullable,
    )


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Create the order tables, grant them and keep supplier reservations across imports."""
    _reserve_stock()
    _drafts()
    _draft_items()
    _orders()
    _items()
    _events()
    _reservations()
    for table in ("order_drafts", "order_draft_items"):
        enable_company_isolation(table)
        grant_to_application(scope, table, APPLICATION_WRITES)
        grant_to_sweeper(table, ("SELECT",))
    for table in SHARED_TABLES:
        enable_company_isolation(table)
        run_ddl(CREATE_SUPPLIER_POLICY, table=table, policy=SUPPLIER_POLICY)
        grant_to_application(scope, table, APPLICATION_WRITES)
        grant_to_sweeper(table, ("SELECT",))
    op.execute(sa.text("CREATE SEQUENCE order_number_seq START WITH 1 INCREMENT BY 1 NO CYCLE"))
    run_ddl(GRANT_SEQUENCE, sequence="order_number_seq", role=scope.application_role)


def _reserve_stock() -> None:
    op.add_column(
        "market_listings",
        sa.Column("reserved_stock", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_market_listings_reserved_not_negative"),
        "market_listings",
        "reserved_stock >= 0",
    )
    op.execute(
        sa.text(
            """CREATE OR REPLACE VIEW public.market_catalog AS
SELECT
    l.id AS listing_id,
    l.product_id AS catalog_product_id,
    p.key AS product_key,
    p.name,
    p.brand,
    p.storage,
    p.category,
    l.sale_price,
    CASE WHEN l.stock IS NULL THEN NULL
         ELSE GREATEST(l.stock - l.reserved_stock, 0) END AS stock,
    l.currency,
    l.sku,
    l.updated_at,
    l.org_id AS supplier_id,
    o.name AS supplier_name,
    o.city AS supplier_city,
    o.status AS supplier_status,
    sp.rating AS supplier_rating,
    sp.delivery_days,
    sp.min_order,
    (
        SELECT count(*)
        FROM public.product_offers po
        WHERE po.org_id = l.org_id AND po.product_id = l.product_id
    ) AS offers_count,
    (
        SELECT count(DISTINCT l2.org_id)
        FROM public.market_listings l2
        JOIN public.catalog_products p2 ON p2.id = l2.product_id
        JOIN public.organizations o2 ON o2.id = l2.org_id
        WHERE p2.key = p.key AND o2.status = 'active' AND o2.state = 'active'
    ) AS supplier_count
FROM public.market_listings l
JOIN public.catalog_products p ON p.id = l.product_id
JOIN public.organizations o ON o.id = l.org_id
LEFT JOIN public.supplier_profiles sp ON sp.org_id = l.org_id
WHERE o.status = 'active' AND o.state = 'active'"""
        )
    )


def _drafts() -> None:
    op.create_table(
        "order_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), server_default="open", nullable=False),
        sa.Column("delivery", sa.Text(), server_default="courier", nullable=False),
        sa.Column("payment", sa.Text(), server_default="pending", nullable=False),
        sa.Column("comment", sa.Text(), server_default="", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_drafts")),
        check("order_drafts", f"status IN ({DRAFT_STATUSES})", "status_known"),
        check("order_drafts", f"delivery IN ({DELIVERY})", "delivery_known"),
        check("order_drafts", f"payment IN ({PAYMENT})", "payment_known"),
        check("order_drafts", "length(comment) <= 2000", "comment_length"),
    )
    op.create_index("ix_order_drafts_org_status", "order_drafts", ["org_id", "status"])
    op.create_index(
        "uq_order_drafts_open",
        "order_drafts",
        ["org_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )


def _draft_items() -> None:
    op.create_table(
        "order_draft_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("draft_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("sku", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.Text(), server_default="RUB", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_draft_items")),
        sa.ForeignKeyConstraint(
            ["draft_id"],
            ["order_drafts.id"],
            name=op.f("fk_order_draft_items_draft_id_order_drafts"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "draft_id",
            "supplier_org_id",
            "product_id",
            name=op.f("uq_order_draft_items_line"),
        ),
        check("order_draft_items", "quantity BETWEEN 1 AND 9999", "quantity_range"),
        check("order_draft_items", "price >= 0", "price_not_negative"),
        check("order_draft_items", "length(currency) = 3", "currency_length"),
    )
    op.create_index("ix_order_draft_items_draft", "order_draft_items", ["draft_id"])


def _orders() -> None:
    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Text(), nullable=False),
        sa.Column("draft_id", sa.Uuid(), nullable=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("store_name", sa.Text(), nullable=False),
        sa.Column("store_city", sa.Text(), server_default="", nullable=False),
        sa.Column("store_contact", sa.Text(), server_default="", nullable=False),
        sa.Column("store_phone", sa.Text(), server_default="", nullable=False),
        sa.Column("supplier_name", sa.Text(), nullable=False),
        sa.Column("supplier_city", sa.Text(), server_default="", nullable=False),
        sa.Column("supplier_contact", sa.Text(), server_default="", nullable=False),
        sa.Column("supplier_phone", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.Text(), server_default="sent", nullable=False),
        sa.Column("payment", sa.Text(), server_default="pending", nullable=False),
        sa.Column("delivery", sa.Text(), server_default="courier", nullable=False),
        sa.Column("comment", sa.Text(), server_default="", nullable=False),
        moment("expected_at", nullable=True),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
        sa.UniqueConstraint("number", name=op.f("uq_orders_number")),
        check("orders", f"status IN ({STATUSES})", "status_known"),
        check("orders", f"payment IN ({PAYMENT})", "payment_known"),
        check("orders", f"delivery IN ({DELIVERY})", "delivery_known"),
        check("orders", "length(comment) <= 2000", "comment_length"),
        check("orders", "length(store_name) BETWEEN 1 AND 120", "store_name_length"),
        check("orders", "length(supplier_name) BETWEEN 1 AND 120", "supplier_name_length"),
    )
    op.create_index("ix_orders_org_status", "orders", ["org_id", "status", "created_at"])
    op.create_index(
        "ix_orders_supplier_status", "orders", ["supplier_org_id", "status", "created_at"]
    )
    op.create_index("ix_orders_draft", "orders", ["draft_id"])


def _items() -> None:
    op.create_table(
        "order_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("sku", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.Text(), server_default="RUB", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_items")),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_items_order_id_orders"),
            ondelete="CASCADE",
        ),
        check("order_items", "quantity BETWEEN 1 AND 9999", "quantity_range"),
        check("order_items", "price >= 0", "price_not_negative"),
        check("order_items", "length(currency) = 3", "currency_length"),
    )
    op.create_index("ix_order_items_order", "order_items", ["order_id"])
    op.create_index("ix_order_items_org_product", "order_items", ["org_id", "product_id"])


def _events() -> None:
    op.create_table(
        "order_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", sa.Text(), nullable=True),
        sa.Column("to_status", sa.Text(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("actor_side", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), server_default="", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_events")),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_events_order_id_orders"),
            ondelete="CASCADE",
        ),
        check("order_events", f"from_status IS NULL OR from_status IN ({STATUSES})", "from_known"),
        check("order_events", f"to_status IN ({STATUSES})", "to_known"),
        check("order_events", f"actor_side IN ({ACTOR_SIDES})", "actor_side_known"),
        check("order_events", "length(note) <= 1000", "note_length"),
    )
    op.create_index("ix_order_events_order", "order_events", ["order_id", "created_at"])


def _reservations() -> None:
    op.create_table(
        "order_reservations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_org_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("state", sa.Text(), server_default="held", nullable=False),
        moment("created_at", default_now=True, nullable=False),
        moment("updated_at", default_now=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_reservations")),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_reservations_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "order_id", "product_id", name=op.f("uq_order_reservations_order_product")
        ),
        check("order_reservations", "quantity BETWEEN 1 AND 9999", "quantity_range"),
        check("order_reservations", f"state IN ({RESERVATION_STATES})", "state_known"),
    )
    op.create_index(
        "ix_order_reservations_held",
        "order_reservations",
        ["supplier_org_id", "product_id", "state"],
    )


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Drop the order tables, the sequence and the reservation column."""
    op.execute(sa.text("DROP SEQUENCE order_number_seq"))
    for table in reversed(SHARED_TABLES):
        run_ddl(DROP_POLICY, table=table, policy=SUPPLIER_POLICY)
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        disable_company_isolation(table)
    for table in ("order_draft_items", "order_drafts"):
        revoke_from_sweeper(table)
        revoke_from_application(scope, table)
        disable_company_isolation(table)
    op.drop_table("order_reservations")
    op.drop_table("order_events")
    op.drop_table("order_items")
    op.drop_table("orders")
    op.drop_table("order_draft_items")
    op.drop_table("order_drafts")
    op.execute(
        sa.text(
            """CREATE OR REPLACE VIEW public.market_catalog AS
SELECT l.id AS listing_id, l.product_id AS catalog_product_id, p.key AS product_key,
       p.name, p.brand, p.storage, p.category, l.sale_price, l.stock, l.currency, l.sku,
       l.updated_at, l.org_id AS supplier_id, o.name AS supplier_name,
       o.city AS supplier_city, o.status AS supplier_status, sp.rating AS supplier_rating,
       sp.delivery_days, sp.min_order,
       (SELECT count(*) FROM public.product_offers po
        WHERE po.org_id = l.org_id AND po.product_id = l.product_id) AS offers_count,
       (SELECT count(DISTINCT l2.org_id) FROM public.market_listings l2
        JOIN public.catalog_products p2 ON p2.id = l2.product_id
        JOIN public.organizations o2 ON o2.id = l2.org_id
        WHERE p2.key = p.key AND o2.status = 'active' AND o2.state = 'active') AS supplier_count
FROM public.market_listings l
JOIN public.catalog_products p ON p.id = l.product_id
JOIN public.organizations o ON o.id = l.org_id
LEFT JOIN public.supplier_profiles sp ON sp.org_id = l.org_id
WHERE o.status = 'active' AND o.state = 'active'"""
        )
    )
    op.drop_constraint(
        op.f("ck_market_listings_reserved_not_negative"), "market_listings", type_="check"
    )
    op.drop_column("market_listings", "reserved_stock")
