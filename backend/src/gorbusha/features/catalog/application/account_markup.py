"""A supplier's markup as the domain reads it: every rule and every product's own markup."""

from collections.abc import Collection, Mapping
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.catalog.domain.markup import (
    MarkupKind,
    MarkupOverride,
    MarkupRule,
    MarkupScope,
)
from gorbusha.features.catalog.infrastructure.market_records import (
    MarkupOverride as MarkupOverrideRecord,
)
from gorbusha.features.catalog.infrastructure.market_records import MarkupRule as MarkupRuleRecord


async def account_markup(
    session: AsyncSession, org_id: UUID, products: Collection[UUID] | None = None
) -> tuple[tuple[MarkupRule, ...], Mapping[UUID, MarkupOverride]]:
    """The rules, and the overrides of every product or of the named ones, by product."""
    rules = tuple(
        MarkupRule(
            id=row.id,
            scope=MarkupScope(row.scope),
            target=row.target,
            kind=MarkupKind(row.kind),
            value=row.value,
            active=row.active,
            priority=row.priority,
        )
        for row in await session.scalars(
            select(MarkupRuleRecord).where(MarkupRuleRecord.org_id == org_id)
        )
    )
    own = select(MarkupOverrideRecord).where(MarkupOverrideRecord.org_id == org_id)
    if products is not None:
        own = own.where(MarkupOverrideRecord.product_id.in_(products))
    overrides = {
        row.product_id: MarkupOverride(MarkupKind(row.kind), row.value)
        for row in await session.scalars(own)
    }
    return rules, overrides
