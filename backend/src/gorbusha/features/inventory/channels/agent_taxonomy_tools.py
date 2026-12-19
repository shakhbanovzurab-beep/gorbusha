"""Leo's taxonomy builder bound to the inventory slice and the Action Gateway."""

from datetime import UTC, datetime
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.application.taxonomy_apply import apply_taxonomy
from gorbusha.features.inventory.application.taxonomy_plan import (
    Path,
    clean_path,
    match_rules,
    validate_paths,
)
from gorbusha.features.inventory.channels.agent_scope import store_org
from gorbusha.features.inventory.channels.agent_taxonomy_specs import (
    TAXONOMY,
    BuildTaxonomy,
    TaxonomyBuilt,
)
from gorbusha.features.inventory.channels.agent_taxonomy_words import TAXONOMY_WORDING


class _Taxonomy:
    """Builds a three-level tree and files goods by server-side rules."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        parts: tuple[StoreProducts, StoreCategories, ActionItems],
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._products, self._categories, self._items = parts

    async def plan(  # noqa: PLR0911 — Validation branches return typed errors
        self, arguments: BuildTaxonomy, context: ToolContext
    ) -> PlannedEffect | ToolError:
        org = await store_org(self._transactions, self._ports, context)
        if org is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        parsed: list[tuple[Path, list[str]]] = []
        for rule in arguments.rules:
            path = clean_path(rule.path)
            if path is None:
                return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "rules"})
            parsed.append((path, rule.keywords))
        overrides: dict[str, Path] = {}
        for override in arguments.overrides:
            path = clean_path(override.path)
            if path is None:
                return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "overrides"})
            overrides[override.sku.strip().casefold()] = path
        paths = validate_paths(tuple([*(path for path, _ in parsed), *overrides.values()]))
        if paths is None:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "rules"})
        try:
            goods = await self._products.assortment(org)
            matched = match_rules(goods, parsed, overrides)
        except ValueError:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "rules"})
        conflict = await self._category_conflict(org, matched.paths)
        if conflict:
            return ToolError(ToolErrorCode.CONFLICT, {"fields": "rules"})
        data: dict[str, JsonValue] = {
            "paths": [list(path) for path in matched.paths],
            "entries": [dict(entry) for entry in matched.entries],
            "goods_total": matched.total,
            "unmatched_count": matched.unmatched_count,
            "unmatched_text": matched.unmatched_text,
        }
        targets = tuple(
            dict.fromkeys(
                [
                    *(f"category:{path[2]}" for path in matched.paths),
                    "inventory:taxonomy",
                ]
            )
        )
        return PlannedEffect(targets, data, org_id=org)

    async def _category_conflict(self, org: UUID, paths: tuple[Path, ...]) -> bool:
        existing = await self._categories.list(org)
        by_name = {item.name.strip().casefold(): item for item in existing}
        names = {item.id: item.name.strip().casefold() for item in existing}
        for path in paths:
            parent: str | None = None
            for name in path:
                found = by_name.get(name.casefold())
                if found is not None:
                    existing_parent = (
                        None if found.parent_id is None else names.get(found.parent_id)
                    )
                    if existing_parent != parent:
                        return True
                parent = name.casefold()
        return False

    @staticmethod
    async def preview(planned: PlannedEffect, context: ToolContext) -> Preview:
        del context
        paths = planned.data.get("paths")
        count = (
            len({str(name) for path in paths if isinstance(path, list) for name in path})
            if isinstance(paths, list)
            else 0
        )
        total = int(str(planned.data.get("goods_total") or 0))
        return Preview(TAXONOMY_WORDING.key, {"categories": count, "goods": total})

    async def execute(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[TaxonomyBuilt]:
        org = await store_org(self._transactions, self._ports, context)
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        raw_paths = planned.data.get("paths")
        paths = (
            tuple(
                path
                for raw in raw_paths
                if isinstance(raw, list) and (path := clean_path(raw)) is not None
            )
            if isinstance(raw_paths, list)
            else ()
        )
        raw_entries = planned.data.get("entries")
        entries = (
            [dict(entry) for entry in raw_entries if isinstance(entry, dict)]
            if isinstance(raw_entries, list)
            else []
        )
        total = int(str(planned.data.get("goods_total") or 0))
        unmatched_count = int(str(planned.data.get("unmatched_count") or 0))
        unmatched_text = str(planned.data.get("unmatched_text") or "")
        try:
            async with self._transactions.begin(context.scope) as session:

                async def effect() -> TaxonomyBuilt:
                    applied = await apply_taxonomy(session, org, paths, entries, datetime.now(UTC))
                    return TaxonomyBuilt(
                        categories_created=applied.categories_created,
                        categories_reused=applied.categories_reused,
                        goods_total=total,
                        goods_assigned=applied.goods_assigned,
                        unmatched_count=unmatched_count,
                        unmatched_text=unmatched_text,
                        verified=applied.verified and unmatched_count == 0,
                    )

                outcome = await self._items.once(
                    session, (key, TAXONOMY.name, total or len(entries)), TaxonomyBuilt, effect
                )
        except ValueError:
            return ToolResult.failed(ToolErrorCode.CONFLICT, fields="rules")
        return ToolResult(outcome)


def taxonomy_tool(
    transactions: Transactions,
    ports: PortDirectory,
    parts: tuple[StoreProducts, StoreCategories, ActionItems],
) -> AgentTool:
    """The bound build-taxonomy write tool."""
    taxonomy = _Taxonomy(transactions, ports, parts)
    return WriteTool(TAXONOMY, taxonomy.plan, taxonomy.preview, taxonomy.execute)
