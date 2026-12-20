"""Leo's compact map of Gorbusha: sections, entities, their owning toolsets and key tools.

The map is part of the stable head of every turn, so Leo goes straight to the toolset that
owns a request instead of searching unrelated spaces. It is English model-facing text,
registered in the model-facing test. The coverage test keeps its areas and key tools equal to
the composition's slices, so adding, renaming or removing a tool fails there until the map is
updated; `system_map_text` also appends any toolset the catalog has and the map does not.
"""

from typing import Final

from gorbusha.features.agent.domain.system_map_areas import SYSTEM_AREAS, SystemArea

HEADER: Final = (
    "Gorbusha system map. Use the owning toolset directly, never scan unrelated spaces; "
    "the owning toolset comes before any general search:"
)
AMBIGUITY: Final = (
    "For an ambiguous term ask first with core__ask_user and concrete options: product "
    "categories can mean the store's own in My products (inventory) or the supplier "
    "catalogue's product categories (catalog, catalog_sql). In My products the store's own "
    "goods and categories are handled only by inventory; do not load catalog or catalog_sql "
    "for them. Never guess or search unrelated spaces."
)
OTHER: Final = "Other toolsets (load only if needed): {names}."
SYSTEM_MAP_TEXTS: Final = (HEADER, AMBIGUITY, OTHER)


def area_line(area: SystemArea) -> str:
    """One area of the map, with its paths, toolsets and key tools."""
    pages = " ".join(area.paths) if area.paths else ""
    toolsets = ", ".join(area.toolsets)
    tools = ", ".join(area.tools)
    where = f" {pages}:" if pages else ":"
    return f"- {area.title}{where} {area.description}; {toolsets} ({tools})."


def system_map_text(known_toolsets: set[str] | None = None) -> str:
    """The map rendered for the system head; unknown catalog toolsets are still named."""
    mapped = {name for area in SYSTEM_AREAS for name in area.toolsets}
    lines = [HEADER, *(area_line(area) for area in SYSTEM_AREAS), AMBIGUITY]
    extra = sorted((known_toolsets or set()) - mapped)
    if extra:
        lines.append(OTHER.format(names=", ".join(extra)))
    return "\n".join(lines)


SYSTEM_MAP: Final = system_map_text()
