"""Markup rules and per-product overrides, with the listing rebuild (G1.4)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.listing_rebuild import lock_catalogue, recompute_listings
from gorbusha.features.catalog.application.markup_events import announce_markup
from gorbusha.features.catalog.application.markup_rules import (
    MarkupRuleDraft,
    MarkupRuleFacts,
    MarkupRulePatch,
    MarkupRules,
    rule_facts,
)
from gorbusha.features.catalog.domain.markup import MarkupKind, MarkupScope
from gorbusha.features.catalog.infrastructure.market_records import (
    MarkupOverride as MarkupOverrideRecord,
)
from gorbusha.features.catalog.infrastructure.market_records import MarkupRule as MarkupRuleRecord
from gorbusha.features.catalog.infrastructure.records import CatalogProduct

MAX_BULK_KEYS = 500


@dataclass(frozen=True, slots=True)
class OverrideValue:
    """A per-product markup."""

    kind: str
    value: Decimal


class Markup:
    """CRUD over rules and overrides; a change of a rule announces the rebuild it needs."""

    def __init__(self, transactions: Transactions, outbox: EventOutbox) -> None:
        self._transactions = transactions
        self._outbox = outbox
        self._rules = MarkupRules(outbox)

    async def rules(self, org_id: UUID) -> tuple[MarkupRuleFacts, ...]:
        """The account's rules, narrowest scope first and highest priority first."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = await session.scalars(
                select(MarkupRuleRecord)
                .where(MarkupRuleRecord.org_id == org_id)
                .order_by(MarkupRuleRecord.scope, MarkupRuleRecord.priority.desc())
            )
            return tuple(rule_facts(row) for row in rows)

    async def create_rule(self, org_id: UUID, draft: MarkupRuleDraft) -> MarkupRuleFacts:
        """Create a rule and announce the listings of its scope."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            return await self._rules.create(session, org_id, draft)

    async def update_rule(
        self, org_id: UUID, rule_id: UUID, patch: MarkupRulePatch
    ) -> MarkupRuleFacts:
        """Change a rule; both the old and the new scope are rebuilt."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            return await self._rules.update(session, org_id, rule_id, patch)

    async def toggle_rule(self, org_id: UUID, rule_id: UUID) -> MarkupRuleFacts:
        """Flip a rule's active flag and rebuild its scope."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            return await self._rules.toggle(session, org_id, rule_id)

    async def delete_rule(self, org_id: UUID, rule_id: UUID) -> None:
        """Remove a rule and rebuild its scope."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await self._rules.delete(session, org_id, rule_id)

    async def override(self, org_id: UUID, key: str, value: OverrideValue) -> None:
        """Set one product's markup and rebuild its listing now."""
        kind = _kind(value.kind)
        if value.value < 0:
            raise AppError("markup_value_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_catalogue(session, org_id)
            product_id = await _product(session, org_id, key)
            await _upsert_overrides(session, org_id, (product_id,), kind, value.value)
            await recompute_listings(session, org_id, {product_id}, self._outbox)

    async def clear_override(self, org_id: UUID, key: str) -> None:
        """Remove a product's override and rebuild its listing now."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_catalogue(session, org_id)
            product_id = await _product(session, org_id, key)
            await session.execute(
                delete(MarkupOverrideRecord).where(
                    MarkupOverrideRecord.org_id == org_id,
                    MarkupOverrideRecord.product_id == product_id,
                )
            )
            await recompute_listings(session, org_id, {product_id}, self._outbox)

    async def bulk_override(self, org_id: UUID, keys: list[str], value: OverrideValue) -> int:
        """Set the same markup on up to 500 products and rebuild their listings."""
        if not 1 <= len(keys) <= MAX_BULK_KEYS:
            raise AppError("markup_keys_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        kind = _kind(value.kind)
        if value.value < 0:
            raise AppError("markup_value_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_catalogue(session, org_id)
            found = set(
                await session.scalars(
                    select(CatalogProduct.id).where(
                        CatalogProduct.org_id == org_id, CatalogProduct.key.in_(keys)
                    )
                )
            )
            if found:
                await _upsert_overrides(session, org_id, sorted(found), kind, value.value)
                await recompute_listings(session, org_id, found, self._outbox)
            return len(found)

    async def clear_all(self, org_id: UUID) -> None:
        """Remove every override and rebuild all listings of the account."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await session.execute(
                delete(MarkupOverrideRecord).where(MarkupOverrideRecord.org_id == org_id)
            )
            await announce_markup(session, self._outbox, org_id, MarkupScope.ALL, "all")


def _kind(value: str) -> MarkupKind:
    try:
        return MarkupKind(value)
    except ValueError as error:
        raise AppError("markup_rule_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error


async def _product(session: AsyncSession, org_id: UUID, key: str) -> UUID:
    product_id = await session.scalar(
        select(CatalogProduct.id).where(CatalogProduct.org_id == org_id, CatalogProduct.key == key)
    )
    if product_id is None:
        raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
    return product_id


async def _upsert_overrides(
    session: AsyncSession,
    org_id: UUID,
    product_ids: Sequence[UUID],
    kind: MarkupKind,
    value: Decimal,
) -> None:
    """Give these products the same markup of their own, in one statement."""
    shared = {"kind": kind.value, "value": value, "updated_at": datetime.now(UTC)}
    statement = pg_insert(MarkupOverrideRecord).values(
        [{"org_id": org_id, "product_id": product_id, **shared} for product_id in product_ids]
    )
    await session.execute(
        statement.on_conflict_do_update(index_elements=["org_id", "product_id"], set_=shared)
    )
