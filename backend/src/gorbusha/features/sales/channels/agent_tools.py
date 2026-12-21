"""Leo's `sales` toolset bound to the store's sales and status changes (G3.1)."""

from uuid import UUID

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
from gorbusha.features.sales.application.manage import SalesManage
from gorbusha.features.sales.application.reads import SalesQuery, SalesReads
from gorbusha.features.sales.channels import agent_words as words
from gorbusha.features.sales.channels.agent_specs import (
    CHANGE_STATUS,
    MAX_TARGETS,
    SALES,
    ChangeSaleStatus,
    SaleItem,
    SaleLine,
    SalesArgs,
    SalesOutput,
    SaleStatusOut,
)
from gorbusha.features.sales.domain.sales import SaleStatus


class _Sales:
    """The store's sales read and write through one bound toolset."""

    def __init__(self, transactions: Transactions, manage: SalesManage, items: ActionItems) -> None:
        self._transactions = transactions
        self._reads = SalesReads(transactions)
        self._manage = manage
        self._items = items

    async def report(self, arguments: SalesArgs, context: ToolContext) -> ToolResult[SalesOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        found = await self._reads.page(
            org,
            SalesQuery(
                period=arguments.days,
                channel=arguments.channel,
                query=arguments.query,
                limit=arguments.limit,
                cursor=arguments.cursor,
                status=arguments.status,
            ),
        )
        return ToolResult(
            SalesOutput(
                revenue=found.totals.revenue,
                average=found.totals.average,
                margin=found.totals.margin,
                paid=found.totals.paid_count,
                pending=found.totals.pending_count,
                refunded=found.totals.refunded_count,
                telegram_share=found.totals.telegram_share,
                sales=[
                    SaleItem(
                        id=sale.id,
                        number=sale.number,
                        channel=sale.channel,
                        status=sale.status,
                        customer=sale.customer,
                        total=sale.total,
                        cost=sale.cost,
                        margin=sale.margin,
                        occurred_at=sale.occurred_at,
                        items=[
                            SaleLine(
                                name=item.name,
                                sku=item.sku,
                                quantity=item.quantity,
                                price=item.price,
                                cost=item.cost,
                            )
                            for item in sale.items
                        ],
                    )
                    for sale in found.items
                ],
                next_cursor=found.next_cursor,
            )
        )

    async def plan(
        self, arguments: ChangeSaleStatus, context: ToolContext
    ) -> PlannedEffect | ToolError:
        org = context.scope.org_id
        if org is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        if arguments.status == SaleStatus.REFUNDED.value and not arguments.reason.strip():
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "reason"})
        if arguments.sale_ids is not None:
            wanted = tuple(dict.fromkeys(arguments.sale_ids))
            found = await self._reads.selection(org, sale_ids=wanted)
            if len(found) != len(wanted):
                return ToolError(ToolErrorCode.NOT_FOUND)
        elif arguments.from_status is not None:
            found = await self._reads.selection(
                org, status=arguments.from_status, limit=MAX_TARGETS + 1
            )
        else:
            found = await self._reads.selection(org, all_sales=True, limit=MAX_TARGETS + 1)
        if not found:
            return ToolError(ToolErrorCode.NOT_FOUND)
        if len(found) > MAX_TARGETS:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "selection"})
        data: dict[str, JsonValue] = {
            "action": "status",
            "status": arguments.status,
            "sale_ids": [str(item.id) for item in found],
            "numbers": [item.number for item in found],
            "count": len(found),
            "reason": arguments.reason.strip(),
        }
        return PlannedEffect(tuple(str(item.id) for item in found), data, org_id=org)

    @staticmethod
    async def preview(planned: PlannedEffect, context: ToolContext) -> Preview:
        del context
        data = planned.data
        raw = data.get("numbers")
        numbers = [str(item) for item in raw] if isinstance(raw, list) else []
        shown = ", ".join(numbers[:20]) + ("…" if len(numbers) > 20 else "")
        reason = str(data.get("reason") or "").strip()
        return Preview(
            words.SALE_STATUS.key,
            {
                "action": "status",
                "count": int(str(data["count"])),
                "status": str(data["status"]),
                "numbers": shown or None,
                "reason": reason or None,
            },
        )

    async def execute(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[SaleStatusOut]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        data = planned.data
        raw = data.get("sale_ids")
        ids = tuple(UUID(str(item)) for item in raw) if isinstance(raw, list) else ()
        status = SaleStatus(str(data["status"]))
        reason = str(data.get("reason") or "")
        async with self._transactions.begin(context.scope) as session:

            async def effect() -> SaleStatusOut:
                changed, unchanged = await self._manage.apply_status_many(
                    session, org, ids, status, reason
                )
                return SaleStatusOut(
                    status=status.value,
                    updated=changed,
                    unchanged=unchanged,
                    changed=changed > 0,
                )

            outcome = await self._items.once(
                session, (key, CHANGE_STATUS.name, len(ids)), SaleStatusOut, effect
            )
        return ToolResult(outcome)


def sales_tools(
    transactions: Transactions, manage: SalesManage, items: ActionItems
) -> tuple[AgentTool, ...]:
    """The bound report and status write of Leo's `sales` toolset, for a store."""
    sales = _Sales(transactions, manage, items)
    return (
        ReadTool(SALES, sales.report),
        WriteTool(CHANGE_STATUS, sales.plan, sales.preview, sales.execute),
    )
