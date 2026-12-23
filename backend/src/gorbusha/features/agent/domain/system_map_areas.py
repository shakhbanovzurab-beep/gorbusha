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
        "category trees may have any number of top-level categories (for example brands at "
        "the top); follow the structure and depth the person asks for and reuse existing "
        "categories instead of adding a wrapper category; category names are unique across "
        "the store",
        ("/store/my-products",),
        ("inventory",),
        (
            "inventory__categories",
            "inventory__edit_category",
            "inventory__delete_category",
            "inventory__build_taxonomy",
        ),
    ),
    SystemArea(
        "Supplier catalogue",
        "supplier products, their categories, prices, offers",
        ("/app/products", "/store/products", "/store/suppliers"),
        ("catalog", "catalog_sql", "marketplace"),
        ("catalog__search_products", "catalog__query"),
    ),
    SystemArea(
        "Orders and sales",
        "orders, purchases, sales, stores; a store reads its sales and changes their status",
        ("/app/orders", "/store/orders", "/store/sales"),
        ("orders", "sales", "stores"),
        ("orders__list", "sales__report", "sales__change_status"),
    ),
    SystemArea(
        "Analytics",
        "the account's numbers: a summary of any period, SQL for the rest, charts",
        ("/app/dashboard", "/store/dashboard"),
        ("analytics",),
        ("analytics__summary", "analytics__query"),
    ),
    SystemArea(
        "Mail and messages",
        "mailbox, messenger",
        ("/app/mail", "/app/messages", "/store/mail", "/store/messages"),
        ("mail", "messages"),
        ("mail__search",),
    ),
    SystemArea(
        "Tasks and boards",
        "tasks, Kanban boards, projects",
        ("/app/kanban", "/store/kanban"),
        ("tasks", "boards"),
        ("tasks__search",),
    ),
    SystemArea(
        "Meetings and calendar",
        "video meetings, recordings, notes, calendar",
        ("/app/meetings", "/store/meetings", "/app/calendar", "/store/calendar"),
        ("meetings", "notes", "calendar"),
        ("notes__search", "calendar__events"),
    ),
    SystemArea(
        "Files and whiteboards",
        "files, folders, whiteboards",
        ("/app/file-manager", "/store/file-manager"),
        ("files", "whiteboards"),
        ("files__search",),
    ),
    SystemArea(
        "Account and memory",
        "profile, plan, usage, memory, Studio context",
        ("/app/profile",),
        ("account", "studio", "memory"),
        ("account__get_profile", "memory__recall"),
    ),
    SystemArea(
        "Support and moderation",
        "tickets, support desk, complaints, moderation",
        ("/app/support",),
        ("support", "support_desk", "moderation"),
        ("support__list_tickets",),
    ),
    SystemArea(
        "Admin platform",
        "platform spend, accounts, people, promotions",
        (),
        ("platform", "oversight", "pricing", "moderation"),
        ("platform__spend_summary",),
    ),
    SystemArea(
        "Core tools",
        "paging, loading, navigation, clarification, web, images",
        (),
        ("core", "web", "images"),
        ("core__ask_user",),
    ),
    SystemArea(
        "Task coordination",
        "durable task plan and isolated subagent for complex multi-step work",
        (),
        ("coordination",),
        ("core__plan", "core__delegate"),
    ),
)
