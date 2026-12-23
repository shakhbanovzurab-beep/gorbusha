"""The catalogue SQL console's allowlist (G1.6).

The safe runner is core's (`core.db.sql_query`); this module names the catalogue tables and
views the console may write. The account predicate comes from row-level security, not from
the statement. Schema changes stay refused: only rows of the allowlisted tables change.
"""

from typing import Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.sql_guard import SqlRefusalError
from gorbusha.core.db.sql_query import SqlAnswer
from gorbusha.core.db.sql_query import SqlRunner as _SqlRunner
from gorbusha.core.db.sql_writes import SqlWrites
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.features.catalog.application.markup_events import announce_markup
from gorbusha.features.catalog.domain.markup import MarkupScope

MAX_ROWS: Final = 1000
MAX_LENGTH: Final = 4000
STORE_ALLOWED_TABLES: Final = frozenset(
    {
        "market_catalog",
        "market_offers",
        "market_listings",
        "organizations",
        "supplier_profiles",
        "catalog_products",
        "product_offers",
    }
)
ALLOWED_TABLES: Final = frozenset(
    {
        "products",
        "catalog_products",
        "catalog_product_aliases",
        "product_offers",
        "vendors",
        "price_lists",
        "price_list_imports",
        "markup_rules",
        "markup_overrides",
        "market_listings",
        "catalog_views",
        "catalog_exports",
        "catalog_automation",
        "catalog_runs",
        "analytics_catalog_health",
    }
)


class SqlRunner(_SqlRunner):
    """The catalogue's runner with its own table allowlist. Without an outbox it reads only —
    Leo's statements, whose changes go through a card instead (ADR 0098 LO-D4). A write of the
    console announces the rebuild of the account's listings in its own transaction: the stores
    see the changed prices and stock, as after an edit on the page."""

    def __init__(
        self,
        transactions: Transactions,
        *,
        max_rows: int = MAX_ROWS,
        max_length: int = MAX_LENGTH,
        outbox: EventOutbox | None = None,
    ) -> None:
        super().__init__(
            transactions,
            allowed_tables=ALLOWED_TABLES,
            max_rows=max_rows,
            max_length=max_length,
            allow_writes=outbox is not None,
        )
        self._outbox = outbox

    async def after_write(self, session: AsyncSession, org_id: UUID) -> None:
        """Announce the rebuild of every listing the statement may have changed."""
        if self._outbox is not None:
            await announce_markup(session, self._outbox, org_id, MarkupScope.ALL, "all")


def catalog_writes(transactions: Transactions) -> SqlWrites:
    """The supplier's catalogue writes, rehearsed before a card and applied after it."""
    return SqlWrites(transactions, allowed_tables=ALLOWED_TABLES, max_length=MAX_LENGTH)


class StoreSqlRunner(_SqlRunner):
    """The store's read-only runner over the market views and the public supplier directory."""

    def __init__(
        self,
        transactions: Transactions,
        *,
        max_rows: int = MAX_ROWS,
        max_length: int = MAX_LENGTH,
    ) -> None:
        super().__init__(
            transactions,
            allowed_tables=STORE_ALLOWED_TABLES,
            max_rows=max_rows,
            max_length=max_length,
            allow_writes=False,
        )


__all__ = [
    "ALLOWED_TABLES",
    "MAX_LENGTH",
    "MAX_ROWS",
    "STORE_ALLOWED_TABLES",
    "SqlAnswer",
    "SqlRefusalError",
    "SqlRunner",
    "StoreSqlRunner",
    "catalog_writes",
]
