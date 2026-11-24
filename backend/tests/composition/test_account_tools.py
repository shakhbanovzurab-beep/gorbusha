"""The account's toolsets in Leo's catalogue (G8.7)."""

from gorbusha.composition.features import FEATURES

ACCOUNT_TOOLS = {
    "catalog.search_products",
    "orders.list",
    "analytics.summary",
    "analytics.breakdown",
    "catalog.product",
    "catalog.match",
    "orders.detail",
    "calendar.events",
    "messages.conversations",
    "messages.history",
    "mail.search",
    "mail.read",
    "whiteboards.list",
    "whiteboards.read",
    "sales.report",
    "support.list_tickets",
}


def test_the_account_domains_declare_their_leo_tools() -> None:
    declared = {tool.name for feature in FEATURES for tool in feature.agent_tools}
    assert declared >= ACCOUNT_TOOLS


def test_the_account_tools_are_reads_over_the_threads_account() -> None:
    tools = {
        tool.name: tool
        for feature in FEATURES
        for tool in feature.agent_tools
        if tool.name in ACCOUNT_TOOLS
    }
    assert set(tools) == ACCOUNT_TOOLS
    assert all(
        tool.toolset
        in {
            "catalog",
            "orders",
            "analytics",
            "calendar",
            "messages",
            "mail",
            "whiteboards",
            "sales",
            "support",
        }
        for tool in tools.values()
    )
