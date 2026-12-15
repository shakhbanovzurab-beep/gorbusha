"""Leo's `catalog.edit_products`: a supplier's products changed in one batch (ADR 0098).

The same edits the catalogue's Excel mode makes — name, brand, category, memory, colour, the
purchase price and stock of the chosen offer, the sale price kept as the product's markup —
for up to 50 products at once. The plan reads each product and freezes every field before and
after; the card lists them. A change can be undone by another, so in a clean run Leo makes it
itself (LO-D1). Each product is changed in its own transaction and its listing rebuilt, so the
stores see it at once; a product that refuses does not stop the others, and the answer says so.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

import structlog
from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.catalog_reads import CatalogDetailFacts, CatalogReads
from gorbusha.features.catalog.application.product_edits import ProductEdits
from gorbusha.features.catalog.channels.agent_edit_words import EDIT_WORDING
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

TOOL: Final = "catalog.edit_products"
FIELDS: Final = ("name", "brand", "category", "storage", "color", "purchase", "sale", "stock")
log = structlog.stdlib.get_logger(__name__)
Category = Literal[
    "phones", "laptops", "wearables", "tablets", "glasses", "audio", "desktops", "accessories",
    "vr", "smart_home",
]  # fmt: skip


class ProductChange(BaseModel):
    """The new values of one product; a field left null stays as it is."""

    model_config = {"extra": "forbid"}

    key: str = Field(min_length=1, max_length=300, description="The product's key.")
    name: str | None = Field(default=None, min_length=1, max_length=300, description="New name.")
    brand: str | None = Field(default=None, min_length=1, max_length=120, description="New brand.")
    category: Category | None = Field(default=None, description="New category.")
    storage: str | None = Field(default=None, max_length=32, description="New memory, e.g. 256GB.")
    color: str | None = Field(default=None, max_length=60, description="New colour.")
    purchase: Decimal | None = Field(default=None, gt=0, description="New purchase price.")
    sale: Decimal | None = Field(default=None, gt=0, description="New sale price for the stores.")
    stock: int | None = Field(default=None, ge=0, le=1_000_000, description="New stock.")


class EditProducts(BaseModel):
    """The products to change."""

    model_config = {"extra": "forbid"}

    changes: list[ProductChange] = Field(min_length=1, max_length=50, description="The changes.")


class Edited(BaseModel):
    """One product's outcome."""

    key: str = Field(description="The product's key before the change.")
    done: bool = Field(description="Whether it changed.")
    code: str | None = Field(description="Why not, when it did not.")


class EditedProducts(BaseModel):
    """What changed."""

    products: list[Edited] = Field(description="One per change, in order.")


EDIT: Final = ToolSpec(
    name=TOOL,
    toolset="catalog",
    description=(
        "Change up to 50 of the supplier's own products at once: name, brand, category, "
        "memory, colour, purchase price, stock, or the sale price the stores see. Find the keys "
        "with catalog.search_products or catalog.query first; a null field stays as it is. The "
        "market listings follow at once."
    ),
    input=EditProducts,
    output=EditedProducts,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=("catalog",),
    result_budget=1_500,
    timeout=timedelta(seconds=60),
    previews=(EDIT_WORDING,),
)


def _before(detail: CatalogDetailFacts) -> dict[str, JsonValue]:
    return {
        "name": detail.name, "brand": detail.brand, "category": detail.category,
        "storage": detail.storage, "color": detail.color, "purchase": str(detail.purchase),
        "sale": str(detail.sale), "stock": detail.stock,
    }  # fmt: skip


class _Edits:
    """The reads, the edits and the ledger of one bound tool."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        parts: tuple[ProductEdits, ActionItems],
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._edits, self._items = parts
        self._reads = CatalogReads(transactions)

    async def _supplier(self, context: ToolContext) -> UUID | None:
        org = context.scope.org_id
        if org is None:
            return None
        async with self._transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
            facts = await self._ports.get(ACCOUNT_READER).account(session, org)
        return org if facts is not None and facts.kind is AccountKind.SUPPLIER else None

    async def plan(
        self, arguments: EditProducts, context: ToolContext
    ) -> PlannedEffect | ToolError:
        """Every product read and its fields frozen before and after."""
        org = await self._supplier(context)
        if org is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        changes: list[JsonValue] = []
        for change in arguments.changes:
            after = change.model_dump(mode="json", exclude_none=True, exclude={"key"})
            if not after:
                return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "changes"})
            try:
                detail = await self._reads.product(org, change.key)
            except AppError:
                return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "changes"})
            before = _before(detail)
            fields: dict[str, JsonValue] = {f: [before[f], after[f]] for f in FIELDS if f in after}
            changes.append({"key": change.key, "name": detail.name, "fields": fields})
        keys = tuple(change.key for change in arguments.changes)
        return PlannedEffect(keys, {"changes": changes}, org_id=org)

    @staticmethod
    async def preview(planned: PlannedEffect, context: ToolContext) -> Preview:
        """Each product with its fields before and after."""
        del context
        lines = [
            f"{change['name']}: "
            + "; ".join(f"{field} {pair[0]} → {pair[1]}" for field, pair in _fields(change))
            for change in _changes(planned)
        ]
        return Preview(EDIT_WORDING.key, {"count": len(lines), "lines": "\n".join(lines)})

    async def execute(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[EditedProducts]:
        """Each product changed once; one refusal does not stop the rest."""
        org = await self._supplier(context)
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        changes = _changes(planned)
        async with self._transactions.begin(context.scope) as session:

            async def effect() -> EditedProducts:
                return EditedProducts(
                    products=[await self._apply(org, change) for change in changes]
                )

            outcome = await self._items.once(
                session, (key, TOOL, len(changes)), EditedProducts, effect
            )
        return ToolResult(outcome)

    async def _apply(self, org: UUID, change: dict[str, JsonValue]) -> Edited:
        product = str(change["key"])
        values: dict[str, object] = {field: pair[1] for field, pair in _fields(change)}
        for money in ("purchase", "sale"):
            if money in values:
                values[money] = Decimal(str(values[money]))
        try:
            await self._edits.update(org, product, values)
        except AppError as error:
            log.info("Правка товара Leo отклонена", code=error.code)
            return Edited(key=product, done=False, code=error.code)
        return Edited(key=product, done=True, code=None)


def _changes(planned: PlannedEffect) -> list[dict[str, JsonValue]]:
    raw = planned.data.get("changes")
    return [dict(item) for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []


def _fields(change: dict[str, JsonValue]) -> list[tuple[str, list[JsonValue]]]:
    raw = change.get("fields")
    if not isinstance(raw, dict):
        return []
    return [(field, list(pair)) for field, pair in raw.items() if isinstance(pair, list)]


def edit_tool(
    transactions: Transactions, ports: PortDirectory, parts: tuple[ProductEdits, ActionItems]
) -> WriteTool[EditProducts, EditedProducts]:
    """The bound product edits of Leo's `catalog` toolset."""
    edits = _Edits(transactions, ports, parts)
    return WriteTool(EDIT, edits.plan, edits.preview, edits.execute)
