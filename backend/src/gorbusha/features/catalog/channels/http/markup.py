"""Markup rules and overrides (`/v1/catalog/markup-*`, G1.4)."""

from decimal import Decimal
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.markup import (
    Markup,
    MarkupRuleDraft,
    MarkupRuleFacts,
    MarkupRulePatch,
    OverrideValue,
)
from gorbusha.features.catalog.channels.http.access import (
    AccountAccess,
    PricesDependency,
    require_prices,
)
from gorbusha.features.catalog.channels.http.catalog import CatalogRowOut, row_out
from gorbusha.features.catalog.domain.markup import MarkupKind, MarkupScope


class MarkupRuleOut(BaseModel):
    """One markup rule."""

    id: UUID
    scope: str
    target: str
    kind: str
    value: Decimal
    active: bool
    priority: int


class MarkupRuleList(BaseModel):
    """The account's rules."""

    items: list[MarkupRuleOut]


class MarkupRuleIn(BaseModel):
    """A new rule."""

    model_config = ConfigDict(extra="forbid")

    scope: MarkupScope
    target: Annotated[str, Field(min_length=1, max_length=200)]
    kind: MarkupKind
    value: Annotated[Decimal, Field(ge=0)]
    active: bool = True
    priority: Annotated[int, Field(ge=0)] = 0


class MarkupRulePatchIn(BaseModel):
    """The fields of a rule to change."""

    model_config = ConfigDict(extra="forbid")

    scope: MarkupScope | None = None
    target: Annotated[str | None, Field(min_length=1, max_length=200)] = None
    kind: MarkupKind | None = None
    value: Annotated[Decimal | None, Field(ge=0)] = None
    active: bool | None = None
    priority: Annotated[int | None, Field(ge=0)] = None


class OverrideIn(BaseModel):
    """A product's own markup."""

    model_config = ConfigDict(extra="forbid")

    kind: MarkupKind
    value: Annotated[Decimal, Field(ge=0)]


class BulkOverrideIn(BaseModel):
    """The same markup for several products."""

    model_config = ConfigDict(extra="forbid")

    keys: Annotated[list[str], Field(min_length=1, max_length=500)]
    kind: MarkupKind
    value: Annotated[Decimal, Field(ge=0)]


class BulkUpdated(BaseModel):
    """How many products the bulk override touched."""

    updated: int


def rule_out(facts: MarkupRuleFacts) -> MarkupRuleOut:
    return MarkupRuleOut(
        id=facts.id,
        scope=facts.scope,
        target=facts.target,
        kind=facts.kind,
        value=facts.value,
        active=facts.active,
        priority=facts.priority,
    )


def build_markup_router(
    markups: Markup,
    reads: CatalogReads,
    transactions: HomeTransactions,
    ports: PortDirectory,
) -> APIRouter:
    """The rules, their toggle, and the per-product overrides."""
    router = APIRouter(prefix="/v1/catalog", tags=["catalog"])
    dependency = require_prices(transactions, ports)
    _rule_routes(router, markups, dependency)
    _override_routes(router, markups, reads, dependency)
    return router


def _rule_routes(router: APIRouter, markups: Markup, dependency: PricesDependency) -> None:
    @router.get("/markup-rules")
    async def list_rules(
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> MarkupRuleList:
        """The account's rules, narrowest scope and highest priority first."""
        found = await markups.rules(access.home, access.account_id)
        return MarkupRuleList(items=[rule_out(item) for item in found])

    @router.post("/markup-rules", status_code=HTTPStatus.CREATED)
    async def create_rule(
        body: MarkupRuleIn, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> MarkupRuleOut:
        """Create a rule; its scope is rebuilt by a bulk task."""
        facts = await markups.create_rule(
            access.home,
            access.account_id,
            MarkupRuleDraft(
                body.scope.value,
                body.target,
                body.kind.value,
                body.value,
                body.active,
                body.priority,
            ),
        )
        return rule_out(facts)

    @router.patch("/markup-rules/{rule_id}")
    async def update_rule(
        rule_id: UUID,
        body: MarkupRulePatchIn,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> MarkupRuleOut:
        """Change a rule; the old and the new scope are rebuilt."""
        facts = await markups.update_rule(
            access.home,
            access.account_id,
            rule_id,
            MarkupRulePatch(
                scope=None if body.scope is None else body.scope.value,
                target=body.target,
                kind=None if body.kind is None else body.kind.value,
                value=body.value,
                active=body.active,
                priority=body.priority,
            ),
        )
        return rule_out(facts)

    @router.delete("/markup-rules/{rule_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_rule(
        rule_id: UUID, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> Response:
        """Remove a rule and rebuild its scope."""
        await markups.delete_rule(access.home, access.account_id, rule_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @router.post("/markup-rules/{rule_id}/toggle")
    async def toggle_rule(
        rule_id: UUID, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> MarkupRuleOut:
        """Flip a rule's active flag and rebuild its scope."""
        return rule_out(await markups.toggle_rule(access.home, access.account_id, rule_id))


def _override_routes(
    router: APIRouter,
    markups: Markup,
    reads: CatalogReads,
    dependency: PricesDependency,
) -> None:
    @router.post("/products/overrides")
    async def bulk_override(
        body: BulkOverrideIn, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> BulkUpdated:
        """Set the same markup on up to 500 products."""
        updated = await markups.bulk_override(
            access.home,
            access.account_id,
            body.keys,
            OverrideValue(body.kind.value, body.value),
        )
        return BulkUpdated(updated=updated)

    @router.delete("/products/overrides", status_code=HTTPStatus.NO_CONTENT)
    async def clear_all(
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> Response:
        """Remove every override; the whole account's listings are rebuilt."""
        await markups.clear_all(access.home, access.account_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @router.post("/products/by-key/override")
    async def set_override(
        key: Annotated[str, Query(min_length=1, max_length=400)],
        body: OverrideIn,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> CatalogRowOut:
        """Set one product's markup and return its row."""
        await markups.override(
            access.home, access.account_id, key, OverrideValue(body.kind.value, body.value)
        )
        return row_out(await reads.row(access.home, access.account_id, key))

    @router.delete("/products/by-key/override")
    async def clear_override(
        key: Annotated[str, Query(min_length=1, max_length=400)],
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> CatalogRowOut:
        """Remove one product's markup and return its row."""
        await markups.clear_override(access.home, access.account_id, key)
        return row_out(await reads.row(access.home, access.account_id, key))
