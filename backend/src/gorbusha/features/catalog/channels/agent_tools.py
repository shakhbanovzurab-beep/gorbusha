"""Leo's `catalog` toolset assembled: the account's products and the market (G8.7).

The account is the thread's, never an id the model names, so a question asked in one account
never reads another's rows.
"""

from typing import Final

from gorbusha.core.agent_tools.bindings import AgentTool
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.market_reads import MarketReads
from gorbusha.features.catalog.application.markup_rules import MarkupRules
from gorbusha.features.catalog.channels.agent_match import MATCH, match_tool
from gorbusha.features.catalog.channels.agent_product import PRODUCT, product_tool
from gorbusha.features.catalog.channels.agent_rows import ROWS
from gorbusha.features.catalog.channels.agent_search import SEARCH_PRODUCTS, search_tool
from gorbusha.features.catalog.channels.agent_settings import SETTINGS_WRITE, settings_tool
from gorbusha.features.catalog.channels.agent_sql import QUERY, SCHEMA, SQL_EDITOR, sql_tools
from gorbusha.features.catalog.channels.agent_suppliers import SUPPLIERS, suppliers_tool

CATALOG_TOOLS: Final = (
    SEARCH_PRODUCTS, PRODUCT, MATCH, QUERY, SUPPLIERS, SCHEMA, SQL_EDITOR, SETTINGS_WRITE, ROWS,
)  # fmt: skip


def catalog_tools(
    transactions: Transactions, ports: PortDirectory, rules: MarkupRules, items: ActionItems
) -> tuple[AgentTool, ...]:
    """The bound catalogue reads and settings write of Leo's `catalog` toolset."""
    market = MarketReads(transactions)
    return (
        search_tool(transactions, ports, market),
        product_tool(transactions, ports),
        match_tool(transactions, ports),
        suppliers_tool(transactions, ports, market),
        *sql_tools(transactions, ports),
        settings_tool(transactions, rules, items),
    )
