"""Side-deleted orders stay hidden from raw SQL and analytics for that side (2026-12-17).

The store and supplier each hide an order on their side by setting a deletion marker. The
application queries filter those markers, and analytics SQL runs under the same app role;
a restrictive SELECT policy keeps the rows and their lines and events consistent for Leo.
The marker equals `now()` during the transaction that sets it, so PostgreSQL lets that update
pass its read policy, and the order is hidden from every later transaction.
"""

from typing import Final

from gorbusha.core.db.migration_scope import MigrationScope, run_ddl

revision: str = "318902f38cee"
down_revision: str | None = "32828de7a6a3"
branch_labels: str | None = None
depends_on: str | None = None

ORDER = "orders"
ITEMS = "order_items"
EVENTS = "order_events"
ORDER_POLICY = "order_side_visibility"
ITEMS_POLICY = "order_item_side_visibility"
EVENTS_POLICY = "order_event_side_visibility"
CREATE_ORDER_POLICY: Final = (
    "CREATE POLICY %(policy)s ON %(table)s AS RESTRICTIVE FOR SELECT TO %(role)s USING ("
    "((org_id = (SELECT app_org_id()) OR org_id = ANY ((SELECT app_member_org_ids())::uuid[])) "
    "AND (store_deleted_at IS NULL OR store_deleted_at = now())) OR "
    "((supplier_org_id = (SELECT app_org_id()) OR supplier_org_id = ANY "
    "((SELECT app_member_org_ids())::uuid[])) "
    "AND (supplier_deleted_at IS NULL OR supplier_deleted_at = now())))"
)
CREATE_CHILD_POLICY: Final = (
    "CREATE POLICY %(policy)s ON %(table)s AS RESTRICTIVE FOR SELECT TO %(role)s "
    "USING (EXISTS (SELECT 1 FROM public.orders AS o WHERE o.id = %(table)s.order_id))"
)
DROP_POLICY: Final = "DROP POLICY %(policy)s ON %(table)s"
POLICIES: Final = ((ITEMS, ITEMS_POLICY), (EVENTS, EVENTS_POLICY))


def upgrade(scope: MigrationScope) -> None:
    """Hide side-deleted orders, their lines and their events from application SQL reads."""
    run_ddl(CREATE_ORDER_POLICY, table=ORDER, policy=ORDER_POLICY, role=scope.application_role)
    for table, policy in POLICIES:
        run_ddl(CREATE_CHILD_POLICY, table=table, policy=policy, role=scope.application_role)


def downgrade(scope: MigrationScope) -> None:
    """Drop the restrictive read policies."""
    del scope
    for table, policy in reversed(POLICIES):
        run_ddl(DROP_POLICY, table=table, policy=policy)
    run_ddl(DROP_POLICY, table=ORDER, policy=ORDER_POLICY)
