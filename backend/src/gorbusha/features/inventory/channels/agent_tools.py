"""Leo's `inventory` toolset bound to the store's goods (ADR 0098 package 4).

The goods are read as "My products" builds them; a change names a bought good by its platform
product and a manual item by its row. A wanted number of units on hand becomes the stock
correction the page keeps — on hand = bought - sold + correction for a bought good, correction -
sold for a manual item — and only the fields named change, so a bought good's own retail price
stays unset when only its stock is corrected and the markup keeps pricing it. Every card freezes
each good before and after; each good changes in its own transaction, and a refusal does not
stop the others.
"""

from dataclasses import replace
from decimal import Decimal
from uuid import UUID

import structlog
from pydantic import JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool, WriteTool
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
from gorbusha.features.inventory.application.assortment import (
    AssortmentFilters,
    filter_items,
    totals_of,
)
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.markup import StoreMarkups
from gorbusha.features.inventory.application.products import PurchaseSettings, StoreProducts
from gorbusha.features.inventory.channels.agent_category_tools import category_tools
from gorbusha.features.inventory.channels.agent_changes import (
    MissingTargetsError,
    edit_plan,
    goods_model,
    manual_draft,
    removal_plan,
    removal_targets,
    targets_for,
)
from gorbusha.features.inventory.channels.agent_rule_plan import (
    NothingFitsError,
    apply_rule,
    rule_plan,
    rule_targets,
)
from gorbusha.features.inventory.channels.agent_scope import store_org
from gorbusha.features.inventory.channels.agent_specs import (
    ADD,
    EDIT,
    GOODS,
    MARKUP,
    REMOVE,
    AddGoods,
    Changed,
    Edited,
    EditGoods,
    Goods,
    ListGoods,
    RemoveGoods,
    SetMarkup,
)
from gorbusha.features.inventory.channels.agent_taxonomy_tools import taxonomy_tool
from gorbusha.features.inventory.channels.agent_words import CHANGE_WORDING, REMOVE_ALL_WORDING
from gorbusha.features.inventory.domain.products import ProductPatch

log = structlog.stdlib.get_logger(__name__)


def _entries(planned: PlannedEffect) -> list[dict[str, JsonValue]]:
    raw = planned.data.get("entries")
    return [dict(item) for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []


class _Inventory:
    """The store's goods, markup and ledger of one bound toolset."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        parts: tuple[StoreProducts, StoreCategories, StoreMarkups, ActionItems],
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._products, self._categories, self._markups, self._items = parts

    async def goods(self, arguments: ListGoods, context: ToolContext) -> ToolResult[Goods]:
        org = await store_org(self._transactions, self._ports, context)
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        category = (arguments.category or "").strip()
        filters = AssortmentFilters(
            query=arguments.query,
            stock=arguments.stock,
            category=category,
            uncategorized=arguments.category is not None and not category,
            limit=arguments.limit,
            cursor=arguments.cursor,
        )
        markup = await self._markups.get(org)
        if arguments.view == "compact":
            if category:
                keys = await self._categories.subtree_keys(org, category)
                filters = replace(filters, category_keys=keys)
            items = filter_items(await self._products.assortment(org), filters)
            return ToolResult(goods_model(items, totals_of(items), markup, compact=True))
        try:
            page = await self._products.list(org, filters)
        except AppError as error:
            if error.code == "store_product_cursor_invalid":
                return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS, fields="cursor")
            raise
        return ToolResult(
            goods_model(page.items, page.totals, markup, next_cursor=page.next_cursor)
        )

    async def plan(self, arguments: object, context: ToolContext) -> PlannedEffect | ToolError:
        """Any of the four changes frozen with each good before and after."""
        org = await store_org(self._transactions, self._ports, context)
        if org is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        try:
            if isinstance(arguments, EditGoods) and arguments.rule is not None:
                scopes = {
                    name: await self._categories.subtree_keys(org, name)
                    for name in arguments.rule.categories
                }
                data = rule_plan(await self._products.assortment(org), arguments.rule, scopes)
                return PlannedEffect(rule_targets(data), data, org_id=org)
            action, entries, lines = await self._frozen(org, arguments)
        except (MissingTargetsError, NothingFitsError) as error:
            return error.tool_error()
        except LookupError:
            return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "changes"})
        except ValueError:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "changes"})
        data = {"action": action, "entries": entries, "lines": lines}
        if isinstance(arguments, RemoveGoods) and arguments.all:
            data["all"] = len(entries)
        return PlannedEffect(targets_for(action, entries), data, org_id=org)

    async def _frozen(
        self, org: UUID, arguments: object
    ) -> tuple[str, list[JsonValue], list[JsonValue]]:
        if isinstance(arguments, SetMarkup):
            now = await self._markups.get(org)
            line = f"{now.kind} {now.value} → {arguments.kind} {arguments.value}"
            changed = now.kind != arguments.kind or now.value != arguments.value
            entry: dict[str, JsonValue] = {
                "kind": arguments.kind,
                "value": str(arguments.value),
                "changed": changed,
            }
            return "markup", [entry], [line]
        if isinstance(arguments, AddGoods):
            items = [item.model_dump(mode="json") for item in arguments.items]
            return (
                "add",
                list(items),
                [
                    f"{i.sku} {i.name}"
                    + (f" [{i.category}]" if i.category else "")
                    + f": {i.retail_price} × {i.stock}"
                    for i in arguments.items
                ],
            )
        goods = await self._products.assortment(org)
        if isinstance(arguments, RemoveGoods):
            entries, lines = removal_plan(goods, arguments)
            return "remove", entries, lines
        if not isinstance(arguments, EditGoods) or arguments.changes is None:
            raise ValueError
        return ("edit", *edit_plan(goods, arguments.changes))

    @staticmethod
    async def preview(planned: PlannedEffect, context: ToolContext) -> Preview:
        del context
        all_count = planned.data.get("all")
        if isinstance(all_count, int):
            return Preview(REMOVE_ALL_WORDING.key, {"count": all_count})
        lines = planned.data.get("lines")
        shown = [str(line) for line in lines] if isinstance(lines, list) else []
        # Карточка правила показывает первые строки, а число — всех товаров.
        count = int(str(planned.data.get("count", len(shown))))
        return Preview(
            CHANGE_WORDING.key,
            {"action": str(planned.data["action"]), "count": count, "lines": "\n".join(shown)},
        )

    async def execute(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[Changed]:
        """Each good changed once; one refusal does not stop the rest."""
        org = await store_org(self._transactions, self._ports, context)
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        action, entries = str(planned.data["action"]), _entries(planned)
        raw = planned.data.get("entries")
        raw_entries: list[JsonValue] = raw if isinstance(raw, list) else []
        async with self._transactions.begin(context.scope) as session:
            if "figures" in planned.data:
                item = (key, "inventory.edit", len(entries))
                written = await self._items.once(
                    session, item, Edited, lambda: apply_rule(session, org, planned.data)
                )
                return ToolResult(written)

            async def effect() -> Changed:
                if action == "remove":
                    done = await self._products.bulk_delete(org, removal_targets(raw_entries))
                    return Changed(done=done, refused=[], changed=done > 0)
                refused: list[str] = []
                done = 0
                for entry in entries:
                    if not bool(entry.get("changed", True)):
                        continue
                    try:
                        await self._apply(org, action, entry)
                    except AppError as error:
                        log.info("Правка моих товаров отклонена", code=error.code)
                        refused.append(error.code)
                    else:
                        done += 1
                return Changed(done=done, refused=refused, changed=done > 0)

            count = len(raw_entries) if action == "remove" else len(entries)
            outcome = await self._items.once(
                session, (key, f"inventory.{action}", count), Changed, effect
            )
        return ToolResult(outcome)

    async def _apply(self, org: UUID, action: str, entry: dict[str, JsonValue]) -> None:
        if action == "markup":
            await self._markups.set(org, str(entry["kind"]), Decimal(str(entry["value"])))
        elif action == "add":
            await self._products.create_manual(org, manual_draft(entry))
        else:
            await self._edit(org, entry)

    async def _edit(self, org: UUID, entry: dict[str, JsonValue]) -> None:
        retail = entry.get("retail_price")
        price = None if retail is None else Decimal(str(retail))
        adjustment = entry.get("adjustment")
        target = entry.get("new_category")
        if entry.get("row") is None:
            # Своих настроек у купленного товара нет: цены нет, коррекция нулевая.
            category = str(target if target is not None else entry.get("category") or "")
            settings = PurchaseSettings(price, int(str(adjustment or 0)), category)
            await self._products.set_purchase_settings(
                org, UUID(str(entry["product_id"])), settings
            )
            return
        provided = {
            name
            for name, value in (("retail_price", retail), ("stock_adjustment", adjustment))
            if value is not None
        }
        if target is not None:
            provided.add("category")
        patch = ProductPatch(
            frozenset(provided),
            retail_price=price,
            stock_adjustment=None if adjustment is None else int(str(adjustment)),
            category=None if target is None else str(target),
        )  # fmt: skip
        await self._products.update(org, UUID(str(entry["row"])), patch)


def inventory_tools(
    transactions: Transactions,
    ports: PortDirectory,
    parts: tuple[StoreProducts, StoreCategories, StoreMarkups, ActionItems],
) -> tuple[AgentTool, ...]:
    """The bound goods and category tools of Leo's `inventory` toolset, for a store."""
    products, categories, _markups, items = parts
    inventory = _Inventory(transactions, ports, parts)
    return (
        ReadTool(GOODS, inventory.goods),
        *(WriteTool(spec, inventory.plan, inventory.preview, inventory.execute)
          for spec in (EDIT, ADD, REMOVE, MARKUP)),
        *category_tools(transactions, ports, (categories, products, items)),
        taxonomy_tool(transactions, ports, (products, categories, items)),
    )  # fmt: skip
