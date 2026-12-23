"""The toolsets a turn's page brings: its cabinet section and the subject it shows (ADR 0068
AG-D7). They come to the turn whole, whatever the room."""

from collections.abc import Mapping
from typing import Final

from gorbusha.features.agent.application.surface_digest import SubjectKind
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.context import clean_path

# Раздел кабинета (`/app/<раздел>`) и наборы, которые он приносит.
SURFACE_TOOLSETS: Final[Mapping[str, tuple[str, ...]]] = {
    "meetings": ("notes",), "notes": ("notes",), "kanban": ("tasks",), "tasks": ("tasks",),
    "projects": ("tasks",), "file-manager": ("files",), "folders": ("files",),
    "billing": ("account",), "plans": ("account",), "upgrade": ("account",),
    "profile": ("account",), "products": ("catalog", "catalog_sql"),
    "suppliers": ("catalog",), "orders": ("orders",),
    "stores": ("stores", "orders", "messages"),
    "dashboard": ("analytics",), "sales": ("analytics",), "support": ("support",),
    "mail": ("mail",), "messages": ("messages",), "calendar": ("calendar",),
    "whiteboards": ("whiteboards",),
}  # fmt: skip
# В кабинете магазина (`/store/<раздел>`) рынок и закупки идут вместе (ADR 0098 LO-D7).
STORE_SURFACE_TOOLSETS: Final[Mapping[str, tuple[str, ...]]] = {
    **SURFACE_TOOLSETS,
    "products": ("catalog", "orders"),
    "suppliers": ("catalog", "orders"),
    "orders": ("orders", "catalog"),
    "sales": ("sales", "analytics"),
    "my-products": ("inventory", "analytics"),
}
# В админке (`/admin/<раздел>`) раздел приносит инструменты оператора (ADR 0098 LO-D6); человеку
# они не предлагаются, сколько бы путь ни назвал.
ADMIN_SURFACE_TOOLSETS: Final[Mapping[str, tuple[str, ...]]] = {
    "dashboard": ("platform", "marketplace"), "plans": ("platform", "pricing"),
    "support": ("support_desk",), "complaints": ("moderation",),
    "users": ("oversight", "moderation"),
}  # fmt: skip
SUBJECT_TOOLSETS: Final[Mapping[SubjectKind, str]] = {
    SubjectKind.MEETING: "notes",
    SubjectKind.TASK: "tasks",
    SubjectKind.BOARD: "tasks",
    SubjectKind.FILE: "files",
}


SURFACES: Final[Mapping[str, Mapping[str, tuple[str, ...]]]] = {
    "app": SURFACE_TOOLSETS, "store": STORE_SURFACE_TOOLSETS, "admin": ADMIN_SURFACE_TOOLSETS,
}  # fmt: skip
CABINETS: Final = frozenset(SURFACES)


# Торговля каждой стороны рынка: чтение этих наборов идёт с каждым ходом компании (ADR 0118).
TRADE_TOOLSETS: Final[Mapping[str, frozenset[str]]] = {
    "app": frozenset({"analytics", "catalog", "orders", "stores", "messages"}),
    "store": frozenset({"analytics", "sales", "inventory", "catalog", "orders", "messages"}),
}


def trade_toolsets(payload: TurnPayload) -> frozenset[str]:
    """The toolsets a company's questions about its trade need, whatever the page."""
    if payload.org_id is None:
        return frozenset()
    return TRADE_TOOLSETS.get(_cabinet(payload), frozenset())


def page_section(payload: TurnPayload) -> str:
    """The cabinet section the turn was asked on (`/app/<section>`, `/store/<section>`,
    `/admin/<section>`); empty for none."""
    path = clean_path(payload.path)
    parts = path.strip("/").split("/") if path is not None else []
    return parts[1] if len(parts) > 1 and parts[0] in CABINETS else ""


def surface_toolsets(payload: TurnPayload) -> frozenset[str]:
    """The toolsets the page brings: its section and the subject it shows."""
    names: set[str] = set()
    section = page_section(payload)
    names.update(SURFACES[_cabinet(payload)].get(section, ()))
    if payload.subject_kind is not None:
        names.add(SUBJECT_TOOLSETS[payload.subject_kind])
    return frozenset(names)


def _cabinet(payload: TurnPayload) -> str:
    """Which cabinet the turn was asked in: `app`, `store` or `admin`."""
    path = clean_path(payload.path)
    first = path.strip("/").split("/", 1)[0] if path is not None else ""
    return first if first in CABINETS else "app"
