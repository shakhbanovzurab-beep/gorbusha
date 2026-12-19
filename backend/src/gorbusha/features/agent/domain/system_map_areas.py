"""The curated areas of Gorbusha that Leo's system map describes (English, model-facing)."""

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class SystemArea:
    """One section or family of sections: what it holds and the toolsets that own it."""

    title: str
    description: str
    paths: tuple[str, ...]
    toolsets: tuple[str, ...]
    tools: tuple[str, ...]


SYSTEM_AREAS: Final[tuple[SystemArea, ...]] = (
    SystemArea(
        "My products",
        "store's own goods and categories; use inventory tools only, not the supplier catalog; "
        "a taxonomy tree uses one shared top category, brands as middle level, product lines "
        "as leaves, with globally unique category names",
        ("/store/my-products",),
        ("inventory",),
        (
            "inventory.categories",
            "inventory.delete_category",
            "inventory.build_taxonomy",
        ),
    ),
    SystemArea(
        "Supplier catalogue",
        "supplier products, their categories, prices, offers",
        ("/app/products",),
        ("catalog", "catalog_sql", "marketplace"),
        ("catalog.search_products", "catalog.query"),
    ),
    SystemArea(
        "Orders and sales",
        "orders, purchases, sales, stores",
        ("/app/orders", "/store/orders", "/store/sales"),
        ("orders", "sales", "stores"),
        ("orders.list",),
    ),
    SystemArea(
        "Analytics",
        "dashboards, summaries, breakdowns, SQL",
        ("/app/dashboard",),
        ("analytics",),
        ("analytics.summary", "analytics.query"),
    ),
    SystemArea(
        "Mail and messages",
        "mailbox, messenger",
        ("/app/mail",),
        ("mail", "messages"),
        ("mail.search",),
    ),
    SystemArea(
        "Tasks and boards",
        "tasks, Kanban boards, projects",
        ("/app/kanban",),
        ("tasks", "boards"),
        ("tasks.search",),
    ),
    SystemArea(
        "Meetings and calendar",
        "video meetings, recordings, notes, calendar",
        ("/app/meetings",),
        ("meetings", "notes", "calendar"),
        ("notes.search", "calendar.events"),
    ),
    SystemArea(
        "Files and whiteboards",
        "files, folders, whiteboards",
        ("/app/file-manager",),
        ("files", "whiteboards"),
        ("files.search",),
    ),
    SystemArea(
        "Account and memory",
        "profile, plan, usage, memory, Studio context",
        ("/app/profile",),
        ("account", "studio", "memory"),
        ("account.get_profile", "memory.recall"),
    ),
    SystemArea(
        "Support and moderation",
        "tickets, support desk, complaints, moderation",
        ("/app/support",),
        ("support", "support_desk", "moderation"),
        ("support.list_tickets",),
    ),
    SystemArea(
        "Admin platform",
        "platform spend, accounts, people, promotions",
        (),
        ("platform", "oversight", "pricing", "moderation"),
        ("platform.spend_summary",),
    ),
    SystemArea(
        "Core tools",
        "paging, loading, navigation, clarification, web, images",
        (),
        ("core", "web", "images"),
        ("core.ask_user",),
    ),
    SystemArea(
        "Task coordination",
        "durable task plan and isolated subagent for complex multi-step work",
        (),
        ("coordination",),
        ("core.plan", "core.delegate"),
    ),
)
