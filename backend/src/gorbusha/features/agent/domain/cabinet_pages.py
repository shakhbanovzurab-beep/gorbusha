"""The cabinet's pages Leo may open (`core.navigate`), as the cabinet's router has them.

On 2026-10-28 the model guessed `/app/tasks` for a backlog page that does not exist, and the
web app opened its "not found" page (the owner's report). A path that is none of these pages
is refused with the whole list, so the model corrects itself; the cabinet's test keeps the
list equal to its router's pages, `:name` standing for an id.
"""

import re
from collections.abc import Mapping
from typing import Final

# Страница → что на ней (английский: читает модель); шаблоны — как в маршрутах кабинета.
CABINET_PAGES: Final[Mapping[str, str]] = {
    "/app/calendar": "the calendar",
    "/app/kanban": "Kanban boards with all of the user's tasks",
    "/app/dashboard": "an overview of orders, revenue and prices",
    "/app/orders": "orders and their status",
    "/app/messages": "messages with buyers",
    "/app/mail": "the account mailbox",
    "/app/inbox": "the full-screen mailbox",
    "/app/whiteboards": "whiteboards",
    "/app/whiteboards/:id": "one whiteboard",
    "/app/stores": "shops registered on the platform, our clients",
    "/app/products": (
        "the catalogue of products and supplier offers; tabs: ?tab=sources (prices and "
        "suppliers), ?tab=catalog, ?tab=markup, ?tab=analytics, ?tab=automation, ?tab=sql"
    ),
    "/app/schema": "the catalogue database schema",
    "/app/meetings": "video meetings and their notes",
    "/app/meetings/notes/:id": "one meeting recording and its notes",
    "/app/file-manager": "files",
    "/app/file-manager/folders/:folderId": "one folder of files",
    "/app/notes": "meeting recordings and write-ups",
    "/app/notes/:id": "one meeting recording and its notes",
    "/app/support": "support",
    "/app/upgrade": "plans and upgrades",
}
PAGE_LIST: Final = "; ".join(f"{path} ({about})" for path, about in CABINET_PAGES.items())
_PATTERNS: Final = tuple(
    re.compile("".join(r"[^/]+" if part.startswith(":") else re.escape(part)
                       for part in re.split(r"(:[A-Za-z]+)", page)))
    for page in CABINET_PAGES
)  # fmt: skip


def is_cabinet_page(path: str) -> bool:
    """Whether the path is one of the cabinet's pages, ids filled in."""
    return any(pattern.fullmatch(path) for pattern in _PATTERNS)
