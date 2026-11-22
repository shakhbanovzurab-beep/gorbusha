"""Markup rules and per-product overrides, with the listing rebuild (G1.4)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.catalog.application.importer import recompute_listings
from gorbusha.features.catalog.application.tasks import (
    RECOMPUTE_LISTINGS,
    CatalogTaskSender,
    RecomputePayload,
)
from gorbusha.features.catalog.domain.markup import MarkupKind, MarkupScope
from gorbusha.features.catalog.infrastructure.records import (
    CatalogProduct,
)
from gorbusha.features.catalog.infrastructure.records import (
    MarkupOverride as MarkupOverrideRecord,
)
from gorbusha.features.catalog.infrastructure.records import (
    MarkupRule as MarkupRuleRecord,
)

MAX_BULK_KEYS = 500


@dataclass(frozen=True, slots=True)
class MarkupRuleFacts:
    """One markup rule as the editor lists it."""

    id: UUID
    scope: str
    target: str
    kind: str
    value: Decimal
    active: bool
    priority: int


@dataclass(frozen=True, slots=True)
class MarkupRuleDraft:
    """What creating a rule sends."""

    scope: str
    target: str
    kind: str
    value: Decimal
    active: bool = True
    priority: int = 0


@dataclass(frozen=True, slots=True)
class MarkupRulePatch:
    """The rule fields to change; None keeps the current value."""

    scope: str | None = None
    target: str | None = None
    kind: str | None = None
    value: Decimal | None = None
    active: bool | None = None
    priority: int | None = None


@dataclass(frozen=True, slots=True)
class OverrideValue:
    """A per-product markup."""

    kind: str
    value: Decimal


class Markup:
    """CRUD over rules and overrides, and the rebuild each change schedules."""

    def __init__(
        self,
        transactions: HomeTransactions,
        tasks: CatalogTaskSender,
        outbox: EventOutbox | None = None,
    ) -> None:
        self._transactions = transactions
        self._tasks = tasks
        self._outbox = outbox

    async def rules(self, home: Home, org_id: UUID) -> tuple[MarkupRuleFacts, ...]:
        """The account's rules, narrowest scope first and highest priority first."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = await session.scalars(
                select(MarkupRuleRecord)
                .where(MarkupRuleRecord.org_id == org_id)
                .order_by(MarkupRuleRecord.scope, MarkupRuleRecord.priority.desc())
            )
            return tuple(_facts(row) for row in rows)

    async def create_rule(
        self, home: Home, org_id: UUID, draft: MarkupRuleDraft
    ) -> MarkupRuleFacts:
        """Create a rule and schedule the listings of its scope."""
        scope, kind = _checked(draft.scope, draft.kind, draft.target, draft.value, draft.priority)
        row = MarkupRuleRecord(
            id=new_id(),
            org_id=org_id,
            scope=scope.value,
            target=draft.target,
            kind=kind.value,
            value=draft.value,
            active=draft.active,
            priority=draft.priority,
        )
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            session.add(row)
            facts = _facts(row)
        await self._schedule(home, org_id, scope, draft.target)
        return facts

    async def update_rule(
        self, home: Home, org_id: UUID, rule_id: UUID, patch: MarkupRulePatch
    ) -> MarkupRuleFacts:
        """Change a rule; both the old and the new scope are rebuilt."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            row = await session.get(MarkupRuleRecord, rule_id, with_for_update=True)
            if row is None or row.org_id != org_id:
                raise AppError("markup_rule_not_found", HTTPStatus.NOT_FOUND)
            old = (MarkupScope(row.scope), row.target)
            scope = MarkupScope(patch.scope) if patch.scope is not None else MarkupScope(row.scope)
            kind = MarkupKind(patch.kind) if patch.kind is not None else MarkupKind(row.kind)
            target = patch.target if patch.target is not None else row.target
            value = patch.value if patch.value is not None else row.value
            priority = patch.priority if patch.priority is not None else row.priority
            scope, kind = _checked(scope.value, kind.value, target, value, priority)
            row.scope, row.target, row.kind = scope.value, target, kind.value
            row.value, row.priority = value, priority
            if patch.active is not None:
                row.active = patch.active
            facts = _facts(row)
        await self._schedule(home, org_id, old[0], old[1])
        if (scope, target) != old:
            await self._schedule(home, org_id, scope, target)
        return facts

    async def toggle_rule(self, home: Home, org_id: UUID, rule_id: UUID) -> MarkupRuleFacts:
        """Flip a rule's active flag and rebuild its scope."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            row = await session.get(MarkupRuleRecord, rule_id, with_for_update=True)
            if row is None or row.org_id != org_id:
                raise AppError("markup_rule_not_found", HTTPStatus.NOT_FOUND)
            row.active = not row.active
            facts = _facts(row)
            scope, target = MarkupScope(row.scope), row.target
        await self._schedule(home, org_id, scope, target)
        return facts

    async def delete_rule(self, home: Home, org_id: UUID, rule_id: UUID) -> None:
        """Remove a rule and rebuild its scope."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            row = await session.get(MarkupRuleRecord, rule_id, with_for_update=True)
            if row is None or row.org_id != org_id:
                raise AppError("markup_rule_not_found", HTTPStatus.NOT_FOUND)
            scope, target = MarkupScope(row.scope), row.target
            await session.delete(row)
        await self._schedule(home, org_id, scope, target)

    async def override(self, home: Home, org_id: UUID, key: str, value: OverrideValue) -> None:
        """Set one product's markup and rebuild its listing now."""
        kind = _kind(value.kind)
        if value.value < 0:
            raise AppError("markup_value_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            product_id = await _product(session, org_id, key)
            await _upsert_override(session, org_id, product_id, kind, value.value)
            await session.flush()
            await recompute_listings(session, org_id, {product_id}, outbox=self._outbox)

    async def clear_override(self, home: Home, org_id: UUID, key: str) -> None:
        """Remove a product's override and rebuild its listing now."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            product_id = await _product(session, org_id, key)
            await session.execute(
                delete(MarkupOverrideRecord).where(
                    MarkupOverrideRecord.org_id == org_id,
                    MarkupOverrideRecord.product_id == product_id,
                )
            )
            await recompute_listings(session, org_id, {product_id}, outbox=self._outbox)

    async def bulk_override(
        self, home: Home, org_id: UUID, keys: list[str], value: OverrideValue
    ) -> int:
        """Set the same markup on up to 500 products and rebuild their listings."""
        if not 1 <= len(keys) <= MAX_BULK_KEYS:
            raise AppError("markup_keys_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        kind = _kind(value.kind)
        if value.value < 0:
            raise AppError("markup_value_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            found = {
                key: product_id
                for key, product_id in (
                    await session.execute(
                        select(CatalogProduct.key, CatalogProduct.id).where(
                            CatalogProduct.org_id == org_id, CatalogProduct.key.in_(keys)
                        )
                    )
                ).all()
            }
            for product_id in found.values():
                await _upsert_override(session, org_id, product_id, kind, value.value)
            await session.flush()
            await recompute_listings(session, org_id, set(found.values()), outbox=self._outbox)
            return len(found)

    async def clear_all(self, home: Home, org_id: UUID) -> None:
        """Remove every override and rebuild all listings of the account."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            await session.execute(
                delete(MarkupOverrideRecord).where(MarkupOverrideRecord.org_id == org_id)
            )
        await self._schedule(home, org_id, MarkupScope.ALL, "all")

    async def _schedule(self, home: Home, org_id: UUID, scope: MarkupScope, target: str) -> None:
        try:
            await self._tasks.send(
                RECOMPUTE_LISTINGS,
                RecomputePayload(
                    home=home,
                    org_id=org_id,
                    markup_scope=scope.value,
                    target=None if scope is MarkupScope.ALL else target,
                ),
            )
        except TaskQueueUnavailableError:
            raise AppError("recompute_unavailable", HTTPStatus.SERVICE_UNAVAILABLE) from None


def _checked(
    scope: str, kind: str, target: str, value: Decimal, priority: int
) -> tuple[MarkupScope, MarkupKind]:
    try:
        parsed_scope, parsed_kind = MarkupScope(scope), MarkupKind(kind)
    except ValueError as error:
        raise AppError("markup_rule_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
    clean = target.strip()
    if not clean or len(clean) > 200:
        raise AppError("markup_target_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if parsed_scope is MarkupScope.ALL and clean != "all":
        raise AppError("markup_target_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if value < 0 or priority < 0:
        raise AppError("markup_value_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return parsed_scope, parsed_kind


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


async def _upsert_override(
    session: AsyncSession,
    org_id: UUID,
    product_id: UUID,
    kind: MarkupKind,
    value: Decimal,
) -> None:
    row = await session.get(MarkupOverrideRecord, (org_id, product_id))
    if row is None:
        session.add(
            MarkupOverrideRecord(
                org_id=org_id,
                product_id=product_id,
                kind=kind.value,
                value=value,
                updated_at=datetime.now(UTC),
            )
        )
    else:
        row.kind = kind.value
        row.value = value
        row.updated_at = datetime.now(UTC)


def _facts(row: MarkupRuleRecord) -> MarkupRuleFacts:
    return MarkupRuleFacts(
        id=row.id,
        scope=row.scope,
        target=row.target,
        kind=row.kind,
        value=row.value,
        active=row.active,
        priority=row.priority,
    )
