"""Markup rules written in the caller's transaction, each with the rebuild it announces (G1.4)."""

from dataclasses import dataclass
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.catalog.application.markup_events import announce_markup
from gorbusha.features.catalog.domain.markup import MarkupKind, MarkupScope
from gorbusha.features.catalog.infrastructure.market_records import MarkupRule as MarkupRuleRecord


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


class MarkupRules:
    """Writes markup rules in the caller's transaction, so a caller may fix its own record of
    the change — Leo's item key among them — together with the rule and its rebuild."""

    def __init__(self, outbox: EventOutbox) -> None:
        self._outbox = outbox

    async def create(
        self, session: AsyncSession, org_id: UUID, draft: MarkupRuleDraft
    ) -> MarkupRuleFacts:
        """Create a rule and announce the listings of its scope."""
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
        session.add(row)
        await announce_markup(session, self._outbox, org_id, scope, draft.target)
        return rule_facts(row)

    async def update(
        self, session: AsyncSession, org_id: UUID, rule_id: UUID, patch: MarkupRulePatch
    ) -> MarkupRuleFacts:
        """Change a rule; both the old and the new scope are rebuilt."""
        row = await _locked(session, org_id, rule_id)
        old = (MarkupScope(row.scope), row.target)
        scope = patch.scope if patch.scope is not None else row.scope
        kind = patch.kind if patch.kind is not None else row.kind
        target = patch.target if patch.target is not None else row.target
        value = patch.value if patch.value is not None else row.value
        priority = patch.priority if patch.priority is not None else row.priority
        new_scope, new_kind = _checked(scope, kind, target, value, priority)
        row.scope, row.target, row.kind = new_scope.value, target, new_kind.value
        row.value, row.priority = value, priority
        if patch.active is not None:
            row.active = patch.active
        await announce_markup(session, self._outbox, org_id, *old)
        if (new_scope, target) != old:
            await announce_markup(session, self._outbox, org_id, new_scope, target)
        return rule_facts(row)

    async def toggle(self, session: AsyncSession, org_id: UUID, rule_id: UUID) -> MarkupRuleFacts:
        """Flip a rule's active flag and rebuild its scope."""
        row = await _locked(session, org_id, rule_id)
        row.active = not row.active
        await announce_markup(session, self._outbox, org_id, MarkupScope(row.scope), row.target)
        return rule_facts(row)

    async def delete(self, session: AsyncSession, org_id: UUID, rule_id: UUID) -> None:
        """Remove a rule and rebuild its scope."""
        row = await _locked(session, org_id, rule_id)
        scope, target = MarkupScope(row.scope), row.target
        await session.delete(row)
        await announce_markup(session, self._outbox, org_id, scope, target)


async def _locked(session: AsyncSession, org_id: UUID, rule_id: UUID) -> MarkupRuleRecord:
    """The account's rule, held until the caller's transaction ends."""
    row = await session.get(MarkupRuleRecord, rule_id, with_for_update=True)
    if row is None or row.org_id != org_id:
        raise AppError("markup_rule_not_found", HTTPStatus.NOT_FOUND)
    return row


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


def rule_facts(row: MarkupRuleRecord) -> MarkupRuleFacts:
    """The rule as the editor lists it."""
    return MarkupRuleFacts(
        id=row.id,
        scope=row.scope,
        target=row.target,
        kind=row.kind,
        value=row.value,
        active=row.active,
        priority=row.priority,
    )
