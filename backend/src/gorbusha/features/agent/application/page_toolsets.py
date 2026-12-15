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
    "my-products": ("inventory", "analytics"),
}
SUBJECT_TOOLSETS: Final[Mapping[SubjectKind, str]] = {
    SubjectKind.MEETING: "notes",
    SubjectKind.TASK: "tasks",
    SubjectKind.BOARD: "tasks",
    SubjectKind.FILE: "files",
}


def page_section(payload: TurnPayload) -> str:
    """The cabinet section the turn was asked on (`/app/<section>`); empty for none."""
    path = clean_path(payload.path)
    parts = path.strip("/").split("/") if path is not None else []
    return parts[1] if len(parts) > 1 and parts[0] in {"app", "store"} else ""


def surface_toolsets(payload: TurnPayload) -> frozenset[str]:
    """The toolsets the page brings: its section and the subject it shows."""
    names: set[str] = set()
    section = page_section(payload)
    surfaces = STORE_SURFACE_TOOLSETS if _in_store(payload) else SURFACE_TOOLSETS
    names.update(surfaces.get(section, ()))
    if payload.subject_kind is not None:
        names.add(SUBJECT_TOOLSETS[payload.subject_kind])
    return frozenset(names)


def _in_store(payload: TurnPayload) -> bool:
    """Whether the turn was asked in the store's cabinet (`/store/…`)."""
    path = clean_path(payload.path)
    return path is not None and path.strip("/").split("/", 1)[0] == "store"
