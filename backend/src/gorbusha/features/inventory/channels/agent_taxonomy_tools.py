"""Leo's taxonomy builder bound to the inventory slice and the Action Gateway."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Final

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
from gorbusha.features.inventory.application.categories import CategoryFacts, StoreCategories
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.application.taxonomy_apply import apply_taxonomy
from gorbusha.features.inventory.application.taxonomy_plan import (
    MAX_DEPTH,
    ExistingIssue,
    Path,
    PathIssue,
    clean_path,
    match_rules,
    validate_existing,
    validate_paths,
)
from gorbusha.features.inventory.channels.agent_scope import store_org
from gorbusha.features.inventory.channels.agent_taxonomy_specs import (
    TAXONOMY,
    BuildTaxonomy,
    TaxonomyBuilt,
)
from gorbusha.features.inventory.channels.agent_taxonomy_words import TAXONOMY_WORDING

_PATH_SHAPE: Final = (
    f"every path needs 1 to {MAX_DEPTH} non-empty names up to 120 characters (top level to leaf)"
)
_KEYWORDS_PROBLEM: Final = "each rule needs 1-50 non-empty keywords up to 120 characters"
_ISSUES_PREFIX: Final = (
    "Fix all listed category paths before calling again. A path lists category names from "
    "a top-level category to the leaf; any number of top-level categories is allowed, and "
    "category names are unique across the whole store with exactly one parent. Problems: "
)
_MORE_PROBLEMS: Final = "and {more} more path problems"
_REPEATED_PROBLEM: Final = (
    "category name '{name}' is repeated in path '{shown}'; each name in a path must be "
    "different — rename that level (for example use a distinct leaf name)"
)
_SHARED_PARENT_PROBLEM: Final = (
    "category name '{name}' appears under both '{previous}' and '{current}' "
    "(path '{shown}'); category names are unique in the store and may have only one "
    "parent — give the category a unique name under one of them (for example include "
    "the brand in the name) or move the existing category first"
)
_EXISTING_PARENT_PROBLEM: Final = (
    "category '{name}' already exists under '{actual}', so it cannot be under '{expected}' "
    "in path '{shown}'; reuse its existing parent, move it with inventory.edit_category "
    "first, or choose a unique name"
)
# Тексты отказов таксономии — тоже English model-facing; тест регистрирует их здесь.
TAXONOMY_TEXTS: Final = (
    _PATH_SHAPE,
    _KEYWORDS_PROBLEM,
    _ISSUES_PREFIX,
    _MORE_PROBLEMS,
    _REPEATED_PROBLEM,
    _SHARED_PARENT_PROBLEM,
    _EXISTING_PARENT_PROBLEM,
)
# Поля ответа, которые знает уже план: они заморожены вместе с раскладкой.
REPORTED: Final = ("goods_total", "unmatched_count", "unmatched_text", "filed", "overlaps")
_PATH_SHAPE_ERROR: Final = {"fields": "rules", "problem": _PATH_SHAPE}


class _Taxonomy:
    """Builds a category tree of any depth and files goods by server-side rules."""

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
                return ToolError(ToolErrorCode.INVALID_ARGUMENTS, _PATH_SHAPE_ERROR)
            parsed.append((path, rule.keywords))
        overrides: dict[str, Path] = {}
        for override in arguments.overrides:
            path = clean_path(override.path)
            if path is None:
                return ToolError(ToolErrorCode.INVALID_ARGUMENTS, _PATH_SHAPE_ERROR)
            overrides[override.sku.strip().casefold()] = path
        checked = validate_paths(tuple([*(path for path, _ in parsed), *overrides.values()]))
        if checked.issues:
            return ToolError(
                ToolErrorCode.INVALID_ARGUMENTS,
                {"fields": "rules", "problem": _issues_problem(checked.issues)},
            )
        existing = await self._categories.list(org)
        issues = validate_existing(checked.paths, _existing_parents(existing))
        if issues:
            return ToolError(
                ToolErrorCode.INVALID_ARGUMENTS,
                {"fields": "rules", "problem": _issues_problem(issues)},
            )
        try:
            goods = await self._products.assortment(org)
            matched = match_rules(
                goods,
                parsed,
                overrides,
                filed_leaves=_leaf_names(existing),
            )
        except ValueError:
            return ToolError(
                ToolErrorCode.INVALID_ARGUMENTS,
                {"fields": "rules", "problem": _KEYWORDS_PROBLEM},
            )
        data: dict[str, JsonValue] = {
            "paths": [list(path) for path in matched.paths],
            "entries": [dict(entry) for entry in matched.entries],
            "already_assigned": matched.already_assigned,
            "goods_total": matched.total,
            "unmatched_count": matched.unmatched_count,
            "unmatched_text": matched.unmatched_text,
            "filed": dict(matched.filed),
            "overlaps": [
                {"filed_in": found.filed, "also_fits": found.also_fits, "goods": found.goods,
                 "examples": list(found.examples)}
                for found in matched.overlaps
            ],
        }  # fmt: skip
        targets = tuple(
            dict.fromkeys(
                [
                    *(f"category:{path[-1]}" for path in matched.paths),
                    "inventory:taxonomy",
                ]
            )
        )
        return PlannedEffect(targets, data, org_id=org)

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
        already = int(str(planned.data.get("already_assigned") or 0))
        report = {name: planned.data[name] for name in REPORTED if name in planned.data}
        try:
            async with self._transactions.begin(context.scope) as session:

                async def effect() -> TaxonomyBuilt:
                    applied = await apply_taxonomy(session, org, paths, entries, datetime.now(UTC))
                    verified = applied.verified and not report.get("unmatched_count")
                    return TaxonomyBuilt.model_validate(
                        report
                        | {
                            "categories_created": applied.categories_created,
                            "categories_reused": applied.categories_reused,
                            "goods_assigned": already + applied.goods_assigned,
                            "verified": verified,
                            "settled": verified and not report.get("overlaps"),
                            "changed": applied.changed,
                        }
                    )

                outcome = await self._items.once(
                    session, (key, TAXONOMY.name, len(entries)), TaxonomyBuilt, effect
                )
        except ValueError:
            return ToolResult.failed(ToolErrorCode.CONFLICT, fields="rules")
        return ToolResult(outcome)


def _issues_problem(issues: Sequence[PathIssue | ExistingIssue]) -> str:
    lines = [
        _path_problem(issue) if isinstance(issue, PathIssue) else _existing_problem(issue)
        for issue in issues[:6]
    ]
    more = len(issues) - len(lines)
    if more > 0:
        lines.append(_MORE_PROBLEMS.format(more=more))
    return f"{_ISSUES_PREFIX}{'; '.join(lines)}"


def _path_problem(issue: PathIssue) -> str:
    shown = " > ".join(issue.path)
    if issue.kind == "repeated":
        return _REPEATED_PROBLEM.format(name=issue.name, shown=shown)
    current = " > ".join(issue.parent) or "top level"
    previous = " > ".join(issue.other_parent) or "top level"
    return _SHARED_PARENT_PROBLEM.format(
        name=issue.name, previous=previous, current=current, shown=shown
    )


def _existing_problem(issue: ExistingIssue) -> str:
    shown = " > ".join(issue.path)
    actual = issue.parent or "top level"
    expected = issue.expected or "top level"
    return _EXISTING_PARENT_PROBLEM.format(
        name=issue.name, actual=actual, expected=expected, shown=shown
    )


def _existing_parents(categories: Sequence[CategoryFacts]) -> dict[str, str | None]:
    names = {item.id: item.name for item in categories}
    return {
        item.name.strip().casefold(): (
            None if item.parent_id is None else names.get(item.parent_id)
        )
        for item in categories
    }


def _leaf_names(categories: Sequence[CategoryFacts]) -> frozenset[str]:
    parents = {item.parent_id for item in categories if item.parent_id is not None}
    return frozenset(item.name.strip().casefold() for item in categories if item.id not in parents)


def taxonomy_tool(
    transactions: Transactions,
    ports: PortDirectory,
    parts: tuple[StoreProducts, StoreCategories, ActionItems],
) -> AgentTool:
    """The bound build-taxonomy write tool."""
    taxonomy = _Taxonomy(transactions, ports, parts)
    return WriteTool(TAXONOMY, taxonomy.plan, taxonomy.preview, taxonomy.execute)
