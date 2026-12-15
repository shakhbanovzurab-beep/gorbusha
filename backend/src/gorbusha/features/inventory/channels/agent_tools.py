"""Leo's `inventory` toolset bound to the store's goods (ADR 0098 package 4).

The goods are read as «Мои товары» builds them; a change names a bought good by its platform
product and a manual item by its row. A wanted number of units on hand becomes the stock
correction the page keeps — on hand = bought - sold + correction for a bought good, correction -
sold for a manual item — and only the fields named change, so a bought good's own retail price
stays unset when only its stock is corrected and the markup keeps pricing it. Every card freezes
each good before and after; each good changes in its own transaction, and a refusal does not
stop the others.
"""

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
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.markup import StoreMarkups
from gorbusha.features.inventory.application.products import PurchaseSettings, StoreProducts
from gorbusha.features.inventory.channels.agent_changes import MANUAL, edit_entry, target_of
from gorbusha.features.inventory.channels.agent_specs import (
    ADD,
    EDIT,
    GOODS,
    MARKUP,
    REMOVE,
    AddGoods,
    Changed,
    EditGoods,
    Good,
    Goods,
    ListGoods,
    RemoveGoods,
    SetMarkup,
)
from gorbusha.features.inventory.channels.agent_words import CHANGE_WORDING
from gorbusha.features.inventory.domain.products import AssortmentItem, ManualDraft, ProductPatch
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

log = structlog.stdlib.get_logger(__name__)


def _good(item: AssortmentItem) -> Good:
    return Good(
        id=item.id, product_id=item.product_id, sku=item.sku, name=item.name,
        supplier=item.supplier_name, source=item.source, purchase_price=item.purchase_price,
        retail_price=item.retail_price, stock=item.stock, sold=item.sold,
    )  # fmt: skip


def _entries(planned: PlannedEffect) -> list[dict[str, JsonValue]]:
    raw = planned.data.get("entries")
    return [dict(item) for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []


class _Inventory:
    """The store's goods, markup and ledger of one bound toolset."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        parts: tuple[StoreProducts, StoreMarkups, ActionItems],
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._products, self._markups, self._items = parts

    async def store(self, context: ToolContext) -> UUID | None:
        org = context.scope.org_id
        if org is None:
            return None
        async with self._transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
            facts = await self._ports.get(ACCOUNT_READER).account(session, org)
        return org if facts is not None and facts.kind is AccountKind.STORE else None

    async def goods(self, arguments: ListGoods, context: ToolContext) -> ToolResult[Goods]:
        org = await self.store(context)
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        filters = AssortmentFilters(
            query=arguments.query, stock=arguments.stock, limit=arguments.limit
        )
        page = await self._products.list(org, filters)
        markup = await self._markups.get(org)
        return ToolResult(
            Goods(
                goods=[_good(item) for item in page.items], total=page.totals.count,
                markup_kind=markup.kind, markup_value=markup.value,
            )
        )  # fmt: skip

    async def plan(self, arguments: object, context: ToolContext) -> PlannedEffect | ToolError:
        """Any of the four changes frozen with each good before and after."""
        org = await self.store(context)
        if org is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        try:
            action, entries, lines = await self._frozen(org, arguments)
        except LookupError:
            return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "changes"})
        except ValueError:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "changes"})
        data: dict[str, JsonValue] = {"action": action, "entries": entries, "lines": lines}
        return PlannedEffect(tuple(str(n) for n in range(len(entries))), data, org_id=org)

    async def _frozen(
        self, org: UUID, arguments: object
    ) -> tuple[str, list[JsonValue], list[JsonValue]]:
        if isinstance(arguments, SetMarkup):
            now = await self._markups.get(org)
            line = f"{now.kind} {now.value} → {arguments.kind} {arguments.value}"
            entry: dict[str, JsonValue] = {"kind": arguments.kind, "value": str(arguments.value)}
            return "markup", [entry], [line]
        if isinstance(arguments, AddGoods):
            items = [item.model_dump(mode="json") for item in arguments.items]
            return (
                "add",
                list(items),
                [f"{i.sku} {i.name}: {i.retail_price} × {i.stock}" for i in arguments.items],
            )
        goods = await self._products.assortment(org)
        if isinstance(arguments, RemoveGoods):
            rows = {item.id: item for item in goods if item.id is not None}
            if any(row not in rows for row in arguments.ids):
                raise LookupError
            return (
                "remove",
                [str(row) for row in arguments.ids],
                [rows[row].name for row in arguments.ids],
            )
        if not isinstance(arguments, EditGoods):
            raise ValueError
        return ("edit", *self._edits(goods, arguments))

    @staticmethod
    def _edits(
        goods: tuple[AssortmentItem, ...], arguments: EditGoods
    ) -> tuple[list[JsonValue], list[JsonValue]]:
        bought = {item.product_id: item for item in goods if item.product_id is not None}
        manual = {item.id: item for item in goods if item.source == MANUAL and item.id is not None}
        entries: list[JsonValue] = []
        lines: list[JsonValue] = []
        for change in arguments.changes:
            entry, line = edit_entry(target_of(change, bought, manual), change)
            entries.append(entry)
            lines.append(line)
        return entries, lines

    @staticmethod
    async def preview(planned: PlannedEffect, context: ToolContext) -> Preview:
        del context
        lines = planned.data.get("lines")
        body = "\n".join(str(line) for line in lines) if isinstance(lines, list) else ""
        count = len(lines) if isinstance(lines, list) else 0
        return Preview(
            CHANGE_WORDING.key,
            {"action": str(planned.data["action"]), "count": count, "lines": body},
        )

    async def execute(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[Changed]:
        """Each good changed once; one refusal does not stop the rest."""
        org = await self.store(context)
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        action, entries = str(planned.data["action"]), _entries(planned)
        if action == "remove":
            raw = planned.data.get("entries")
            entries = [{"row": str(row)} for row in raw] if isinstance(raw, list) else []
        async with self._transactions.begin(context.scope) as session:

            async def effect() -> Changed:
                refused: list[str] = []
                for entry in entries:
                    try:
                        await self._apply(org, action, entry)
                    except AppError as error:
                        log.info("Правка моих товаров отклонена", code=error.code)
                        refused.append(error.code)
                return Changed(done=len(entries) - len(refused), refused=refused)

            outcome = await self._items.once(
                session, (key, f"inventory.{action}", len(entries)), Changed, effect
            )
        return ToolResult(outcome)

    async def _apply(self, org: UUID, action: str, entry: dict[str, JsonValue]) -> None:
        if action == "markup":
            await self._markups.set(org, str(entry["kind"]), Decimal(str(entry["value"])))
        elif action == "add":
            await self._products.create_manual(org, _draft(entry))
        elif action == "remove":
            await self._products.delete(org, UUID(str(entry["row"])))
        else:
            await self._edit(org, entry)

    async def _edit(self, org: UUID, entry: dict[str, JsonValue]) -> None:
        retail = entry.get("retail_price")
        price = None if retail is None else Decimal(str(retail))
        adjustment = entry.get("adjustment")
        if entry.get("row") is None:
            # Своих настроек у купленного товара нет: цены нет, коррекция нулевая.
            settings = PurchaseSettings(
                price, int(str(adjustment or 0)), str(entry.get("category") or "")
            )
            await self._products.set_purchase_settings(
                org, UUID(str(entry["product_id"])), settings
            )
            return
        provided = frozenset(
            name
            for name, value in (("retail_price", retail), ("stock_adjustment", adjustment))
            if value is not None
        )
        patch = ProductPatch(
            provided, retail_price=price,
            stock_adjustment=None if adjustment is None else int(str(adjustment)),
        )  # fmt: skip
        await self._products.update(org, UUID(str(entry["row"])), patch)


def _draft(entry: dict[str, JsonValue]) -> ManualDraft:
    def money(name: str) -> Decimal | None:
        value = entry.get(name)
        return None if value is None else Decimal(str(value))

    return ManualDraft(
        sku=str(entry["sku"]), name=str(entry["name"]),
        supplier_name=str(entry.get("supplier_name") or ""),
        purchase_price=money("purchase_price"), retail_price=money("retail_price"),
        stock=int(str(entry.get("stock") or 0)),
    )  # fmt: skip


def inventory_tools(
    transactions: Transactions,
    ports: PortDirectory,
    parts: tuple[StoreProducts, StoreMarkups, ActionItems],
) -> tuple[AgentTool, ...]:
    """The bound read and writes of Leo's `inventory` toolset, for a store."""
    inventory = _Inventory(transactions, ports, parts)
    return (
        ReadTool(GOODS, inventory.goods),
        *(WriteTool(spec, inventory.plan, inventory.preview, inventory.execute)
          for spec in (EDIT, ADD, REMOVE, MARKUP)),
    )  # fmt: skip
