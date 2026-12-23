"""Leo's category tools bound to the store's product categories and their goods (ADR 0098).

A read lists every category with its parent and goods count plus uncategorized goods. A category
edit creates, nests, renames, moves goods, sets markup or sets stock — the last three freeze
every good currently in the category's subtree and change those exact targets, so the card and
execution cannot diverge. A category delete is irreversible and waits for a card; it deletes
the category with all its subcategories and returns all their goods to uncategorized. Every
change goes through the gateway's ledger.
"""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool, WriteTool
from gorbusha.core.agent_tools.bulk import BulkItemResult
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
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.bulk_products import BulkEdit
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.category_delete_batch import delete_many
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.channels.agent_category_bulk_plan import plan_delete_many
from gorbusha.features.inventory.channels.agent_category_cards import failure
from gorbusha.features.inventory.channels.agent_category_cards import (
    preview_delete as category_preview_delete,
)
from gorbusha.features.inventory.channels.agent_category_cards import (
    preview_edit as category_preview_edit,
)
from gorbusha.features.inventory.channels.agent_category_plan import (
    plan_delete as plan_category_delete,
)
from gorbusha.features.inventory.channels.agent_category_plan import plan_edit as plan_category_edit
from gorbusha.features.inventory.channels.agent_category_plan import target_count, targets
from gorbusha.features.inventory.channels.agent_category_specs import (
    CATEGORIES,
    CATEGORY,
    DELETE_CATEGORY,
    Categories,
    CategoryArgs,
    CategoryChanged,
    CategoryDeleted,
    CategorySummary,
    DeleteCategory,
    ListCategories,
)
from gorbusha.features.inventory.channels.agent_scope import store_org


class _Categories:
    """The store's categories and the category-level goods edits of one bound toolset."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        parts: tuple[StoreCategories, StoreProducts, ActionItems],
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._categories, self._products, self._items = parts

    async def listed(
        self, arguments: ListCategories, context: ToolContext
    ) -> ToolResult[Categories]:
        del arguments
        org = await store_org(self._transactions, self._ports, context)
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        known = await self._categories.list(org)
        goods = await self._products.assortment(org)
        uncategorized = sum(1 for item in goods if not item.category.strip())
        names: dict[UUID | None, str] = {category.id: category.name for category in known}
        summaries = [
            CategorySummary(
                name=category.name,
                parent=names.get(category.parent_id),
                goods=category.total_products,
            )
            for category in known
        ]
        return ToolResult(
            Categories(
                categories=sorted(summaries, key=lambda item: item.name.casefold()),
                uncategorized=uncategorized,
                total=len(goods),
            )
        )

    async def plan_edit(
        self, arguments: CategoryArgs, context: ToolContext
    ) -> PlannedEffect | ToolError:
        org = await store_org(self._transactions, self._ports, context)
        if org is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        return await plan_category_edit(org, arguments, self._categories, self._products)

    @staticmethod
    async def preview_edit(planned: PlannedEffect, context: ToolContext) -> Preview:
        del context
        return category_preview_edit(planned)

    async def execute_edit(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[CategoryChanged]:
        org = await store_org(self._transactions, self._ports, context)
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        try:
            async with self._transactions.begin(context.scope) as session:

                async def effect() -> CategoryChanged:
                    return await self._apply(org, planned)

                outcome = await self._items.once(
                    session, (key, CATEGORY.name, target_count(planned)), CategoryChanged, effect
                )
        except AppError as error:
            code, field = failure(error)
            return (
                ToolResult.failed(code) if field is None else ToolResult.failed(code, fields=field)
            )
        return ToolResult(outcome)

    async def _apply(self, org: UUID, planned: PlannedEffect) -> CategoryChanged:
        data = planned.data
        action, name = str(data["action"]), str(data["name"])
        changed = bool(data.get("changed", True))
        if action == "create":
            parent = data.get("parent_id")
            facts = await self._categories.create(
                org, name, None if parent is None else UUID(str(parent))
            )
            return CategoryChanged(action=action, name=facts.name, goods=0, changed=changed)
        if action == "reparent":
            parent = data.get("parent_id")
            facts = await self._categories.move(
                org, name, None if parent is None else UUID(str(parent))
            )
            return CategoryChanged(action=action, name=facts.name, goods=0, changed=changed)
        if action == "rename":
            facts = await self._categories.rename(org, name, str(data["new_name"]))
            return CategoryChanged(
                action=action, name=facts.name, goods=facts.products, changed=changed
            )
        if action == "move":
            destination = str(data.get("destination") or "")
            updated = await self._products.bulk_update(
                org, targets(data), BulkEdit(category=destination)
            )
            return CategoryChanged(
                action=action, name=destination, goods=updated, changed=updated > 0
            )
        if action == "markup":
            edit = BulkEdit(markup_percent=Decimal(str(data["markup_percent"])))
        else:
            edit = BulkEdit(stock=int(str(data["stock"])))
        updated = await self._products.bulk_update(org, targets(data), edit)
        return CategoryChanged(action=action, name=name, goods=updated, changed=updated > 0)

    async def plan_delete(
        self, arguments: DeleteCategory, context: ToolContext
    ) -> PlannedEffect | ToolError:
        org = await store_org(self._transactions, self._ports, context)
        if org is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        if arguments.names is not None:
            return await plan_delete_many(org, arguments, self._categories)
        return await plan_category_delete(org, arguments, self._categories)

    @staticmethod
    async def preview_delete(planned: PlannedEffect, context: ToolContext) -> Preview:
        del context
        return category_preview_delete(planned)

    async def execute_delete(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[CategoryDeleted]:
        org = await store_org(self._transactions, self._ports, context)
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        name = str(planned.data.get("name") or "")
        entries = planned.data.get("entries")
        bulk = bool(planned.data.get("bulk"))
        rows = (
            [dict(item) for item in entries if isinstance(item, dict)]
            if isinstance(entries, list)
            else []
        )
        try:
            async with self._transactions.begin(context.scope) as session:

                async def effect() -> CategoryDeleted:
                    if bulk:
                        outcomes = await delete_many(
                            session, org, rows, datetime.now(UTC), self._ports
                        )
                        items = [
                            BulkItemResult(
                                key=item.name,
                                status="failed" if item.code else "succeeded",
                                code=item.code,
                                detail={"goods": item.goods}
                                | ({"covered_by": item.covered_by} if item.covered_by else {}),
                            )
                            for item in outcomes
                        ]
                        succeeded = sum(1 for item in outcomes if item.code is None)
                        removed = any(
                            item.code is None and item.covered_by is None for item in outcomes
                        )
                        return CategoryDeleted(
                            name="",
                            goods=sum(item.goods for item in outcomes if item.code is None),
                            requested=len(outcomes),
                            succeeded=succeeded,
                            failed=len(outcomes) - succeeded,
                            items=items,
                            changed=removed,
                        )
                    moved = await self._categories.delete(org, name)
                    return CategoryDeleted(
                        name=name,
                        goods=moved,
                        requested=1,
                        succeeded=1,
                        failed=0,
                        items=[
                            BulkItemResult(key=name, status="succeeded", detail={"goods": moved})
                        ],
                        changed=True,
                    )

                outcome = await self._items.once(
                    session,
                    (key, DELETE_CATEGORY.name, len(rows) if bulk else 1),
                    CategoryDeleted,
                    effect,
                )
        except AppError as error:
            code, field = failure(error)
            return (
                ToolResult.failed(code) if field is None else ToolResult.failed(code, fields=field)
            )
        return ToolResult(outcome)


def category_tools(
    transactions: Transactions,
    ports: PortDirectory,
    parts: tuple[StoreCategories, StoreProducts, ActionItems],
) -> tuple[AgentTool, ...]:
    """The bound category read and writes of Leo's `inventory` toolset."""
    categories = _Categories(transactions, ports, parts)
    return (
        ReadTool(CATEGORIES, categories.listed),
        WriteTool(CATEGORY, categories.plan_edit, categories.preview_edit, categories.execute_edit),
        WriteTool(
            DELETE_CATEGORY,
            categories.plan_delete,
            categories.preview_delete,
            categories.execute_delete,
        ),
    )
