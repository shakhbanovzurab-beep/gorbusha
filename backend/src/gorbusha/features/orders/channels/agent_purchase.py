"""Leo's `orders.purchase`: a planned purchase placed on one card (ADR 0098 LO-D7).

The card freezes every line — supplier, product, quantity and the unit price the plan saw —
after checking them against what an order is charged now: a changed price, missing stock, a
supplier's unmet minimum or lines already waiting in the store's draft refuse the purchase
with a reason Leo can act on, so the store never buys at a price it did not see. On approval
the lines go into an empty draft and the draft is sent, one order per supplier, with the
same checks again just before; a failure empties that draft, so nothing half-done is left.
"""

from collections.abc import Sequence
from decimal import Decimal
from typing import Final
from uuid import UUID

import structlog
from pydantic import JsonValue

from gorbusha.core.agent_tools.bindings import ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.orders.application.drafts import AddLine, Drafts
from gorbusha.features.orders.application.realtime import OrderTopics
from gorbusha.features.orders.application.send_live import draft_sender
from gorbusha.features.orders.channels.agent_purchase_plan import PurchasePlanning
from gorbusha.features.orders.channels.agent_purchase_specs import (
    PLAN,
    PURCHASE,
    OrderMade,
    PlanPurchase,
    Purchase,
    Purchased,
    PurchasePlan,
)
from gorbusha.features.orders.channels.agent_purchase_words import PURCHASE_WORDING
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

TOOL: Final = "orders.purchase"
log = structlog.stdlib.get_logger(__name__)


class _RefusedError(Exception):
    """The purchase cannot go as planned; nothing of it is left behind."""

    def __init__(self, code: ToolErrorCode) -> None:
        super().__init__(code.value)
        self.code = code


def money(value: Decimal) -> str:
    """A sum as the card writes it: thousands apart, two decimals."""
    return f"{value:,.2f}".replace(",", " ")


def _merged(lines: Sequence[dict[str, JsonValue]]) -> dict[tuple[str, str], dict[str, JsonValue]]:
    merged: dict[tuple[str, str], dict[str, JsonValue]] = {}
    for line in lines:
        key = (str(line["supplier_id"]), str(line["product_id"]))
        known = merged.get(key)
        if known is not None and str(known["price"]) != str(line["price"]):
            raise _RefusedError(ToolErrorCode.INVALID_ARGUMENTS)
        quantity = int(str(line["quantity"])) + (int(str(known["quantity"])) if known else 0)
        merged[key] = dict(line) | {"quantity": quantity}
    return merged


def frozen(planned: PlannedEffect) -> list[dict[str, JsonValue]]:
    """The lines a card froze."""
    raw = planned.data.get("lines")
    return [dict(line) for line in raw if isinstance(line, dict)] if isinstance(raw, list) else []


def _sum(line: dict[str, JsonValue]) -> Decimal:
    return Decimal(str(line["price"])) * int(str(line["quantity"]))


def _priced(line: dict[str, JsonValue]) -> tuple[str, str, str, int]:
    return (
        str(line["supplier_id"]), str(line["product_id"]), str(line["price"]),
        int(str(line["quantity"])),
    )  # fmt: skip


class _Purchasing:
    """The plan and the purchase of one bound toolset."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        parts: tuple[EventOutbox, ActionItems, OrderTopics | None],
    ) -> None:
        outbox, self._items, topics = parts
        self._transactions = transactions
        self._ports = ports
        self._drafts = Drafts(transactions, ports)
        self._sender = draft_sender(transactions, ports, outbox, topics)
        self._planning = PurchasePlanning(ports)

    async def store(self, context: ToolContext) -> tuple[UUID, UUID] | None:
        """The store and the person acting for it; None outside a store."""
        org, user = context.scope.org_id, context.scope.user_id
        if org is None or user is None:
            return None
        async with self._transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
            facts = await self._ports.get(ACCOUNT_READER).account(session, org)
        return (org, user) if facts is not None and facts.kind is AccountKind.STORE else None

    async def plan(self, arguments: PlanPurchase, context: ToolContext) -> ToolResult[PurchasePlan]:
        if await self.store(context) is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        return ToolResult(await self._planning.plan(arguments))

    async def checked(
        self, org: UUID, lines: Sequence[dict[str, JsonValue]]
    ) -> list[dict[str, JsonValue]]:
        """The lines as an order would take them now, or the reason they cannot go."""
        if any(draft.items for draft in await self._drafts.list(org)):
            raise _RefusedError(ToolErrorCode.CONFLICT)
        merged = _merged(lines)
        by_supplier: dict[UUID, list[UUID]] = {}
        for supplier_key, product_key in merged:
            by_supplier.setdefault(UUID(supplier_key), []).append(UUID(product_key))
        priced: list[dict[str, JsonValue]] = []
        for supplier, products in by_supplier.items():
            supplier_lines = await self._quoted(supplier, products, merged)
            if sum(map(_sum, supplier_lines), Decimal(0)) < await self._minimum(supplier):
                raise _RefusedError(ToolErrorCode.INVALID_ARGUMENTS)
            priced.extend(supplier_lines)
        return priced

    async def _quoted(
        self,
        supplier: UUID,
        products: Sequence[UUID],
        merged: dict[tuple[str, str], dict[str, JsonValue]],
    ) -> list[dict[str, JsonValue]]:
        """One supplier's lines at its current quotes; a changed price or short stock refuses."""
        quotes = await self._ports.get(MARKET_STOCK).quotes(supplier, products)
        priced: list[dict[str, JsonValue]] = []
        for product in products:
            line, quote = merged[(str(supplier), str(product))], quotes.get(product)
            quantity = int(str(line["quantity"]))
            if quote is None:
                raise _RefusedError(ToolErrorCode.NOT_FOUND)
            if quote.price != Decimal(str(line["price"])) or (
                quote.available is not None and quote.available < quantity
            ):
                raise _RefusedError(ToolErrorCode.CONFLICT)
            priced.append({
                "supplier_id": str(supplier), "supplier": quote.supplier_name,
                "product_id": str(product), "name": quote.name, "quantity": quantity,
                "price": str(quote.price), "currency": quote.currency,
            })  # fmt: skip
        return priced

    async def _minimum(self, supplier: UUID) -> Decimal:
        scope = TenancyScope(org_id=supplier)
        async with self._transactions.begin(scope, read_only=True) as session:
            facts = await self._ports.get(ACCOUNT_READER).account(session, supplier)
        return Decimal(facts.supplier.min_order if facts and facts.supplier else 0)

    async def propose(self, arguments: Purchase, context: ToolContext) -> PlannedEffect | ToolError:
        """The purchase frozen line by line at the prices an order takes now."""
        acting = await self.store(context)
        if acting is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        raw: list[dict[str, JsonValue]] = [line.model_dump(mode="json") for line in arguments.lines]
        try:
            lines = await self.checked(acting[0], raw)
        except _RefusedError as refused:
            return ToolError(refused.code, {"fields": "lines"})
        targets = tuple(f"{line['supplier_id']}:{line['product_id']}" for line in lines)
        return PlannedEffect(targets, {"lines": list(lines)}, org_id=acting[0])

    @staticmethod
    async def preview(planned: PlannedEffect, context: ToolContext) -> Preview:
        """Every line, the orders, the units and the total, as the card shows them."""
        del context
        lines = frozen(planned)
        currency = str(lines[0]["currency"]) if lines else "RUB"
        sums = [_sum(line) for line in lines]
        body = "\n".join(
            f"{line['quantity']} × {line['name']} — {line['supplier']} — "
            f"{money(Decimal(str(line['price'])))} = {money(line_sum)} {currency}"
            for line, line_sum in zip(lines, sums, strict=True)
        )
        return Preview(
            PURCHASE_WORDING.key,
            {
                "orders": len({line["supplier_id"] for line in lines}),
                "units": sum(int(str(line["quantity"])) for line in lines),
                "total": f"{money(sum(sums, Decimal(0)))} {currency}",
                "lines": body,
            },
        )

    async def execute(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[Purchased]:
        """The planned lines sent once, as one order per supplier."""
        acting = await self.store(context)
        if acting is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        lines = frozen(planned)
        try:
            async with self._transactions.begin(context.scope) as session:

                async def effect() -> Purchased:
                    return await self._place(acting, lines)

                item = (key, TOOL, len(lines))
                done = await self._items.once(session, item, Purchased, effect)
        except _RefusedError as refused:
            log.info("Закупка Leo не оформлена", code=refused.code.value)
            return ToolResult.failed(refused.code)
        return ToolResult(done)

    async def _place(
        self, acting: tuple[UUID, UUID], lines: list[dict[str, JsonValue]]
    ) -> Purchased:
        """The lines checked again, put into an empty draft and sent; nothing left on failure."""
        org, user = acting
        now = await self.checked(org, lines)
        if [_priced(line) for line in now] != [_priced(line) for line in lines]:
            raise _RefusedError(ToolErrorCode.CONFLICT)
        adds = [
            AddLine(
                UUID(str(line["supplier_id"])),
                UUID(str(line["product_id"])),
                int(str(line["quantity"])),
            )
            for line in lines
        ]
        draft = await self._drafts.create(org, user)
        try:
            await self._drafts.add_items(org, draft.id, adds)
            made = await self._sender.send(org, user, draft.id)
        except AppError as error:
            await self._drafts.discard_open(org, draft.id)
            raise _RefusedError(ToolErrorCode.CONFLICT) from error
        orders = [
            OrderMade(
                id=order.id, number=order.number, supplier=order.supplier_name, total=order.total
            )
            for order in made
        ]
        return Purchased(orders=orders, total=sum((order.total for order in orders), Decimal(0)))


def purchase_tools(
    transactions: Transactions,
    ports: PortDirectory,
    outbox: EventOutbox,
    items: ActionItems,
    topics: OrderTopics | None = None,
) -> tuple[ReadTool[PlanPurchase, PurchasePlan], WriteTool[Purchase, Purchased]]:
    """The bound purchase plan and purchase of Leo's `orders` toolset."""
    purchasing = _Purchasing(transactions, ports, (outbox, items, topics))
    return (
        ReadTool(PLAN, purchasing.plan),
        WriteTool(PURCHASE, purchasing.propose, purchasing.preview, purchasing.execute),
    )
