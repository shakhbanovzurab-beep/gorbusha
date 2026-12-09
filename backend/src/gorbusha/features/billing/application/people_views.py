"""What a person sees of billing: the plans on sale with their own, and the week's tokens.

Prices are in the account's currency — by its country, else by its home — never the
client's. The plan list is the catalogue's plans on sale in the pricing page's order; the
person's own plan joins it when it is no longer sold. Meeting minutes are the month's and
tokens the Monday week's per tier, both of the business calendar (ADR 0058), with the packs
left and the frontier models used this week. The catalogue (EU) and the person's home are
read at once.
"""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.costs.records import ProviderCost
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.application.catalogue import CATALOGUE_SCOPE
from gorbusha.features.billing.application.entitlement_snapshots import EntitlementSnapshots
from gorbusha.features.billing.application.minutes import MinutesMeter
from gorbusha.features.billing.application.tokens import COUNTED_ORIGIN, WEEK, packs_left
from gorbusha.features.billing.contracts import (
    EntitlementSnapshot,
    EntitlementSource,
    EntitlementsUnavailableError,
)
from gorbusha.features.billing.domain.currency import account_currency
from gorbusha.features.billing.domain.money import Currency
from gorbusha.features.billing.domain.plans import ModelTier, Plan
from gorbusha.features.billing.infrastructure.catalogue_rows import plan_of
from gorbusha.features.billing.infrastructure.plan_records import TariffRecord
from gorbusha.features.billing.infrastructure.token_records import TokenUsageRecord
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER, Principal
from gorbusha.features.workspaces.contracts import ACCOUNT_READER

FRONTIER_CLASS: Final = "expensive"


@dataclass(frozen=True, slots=True)
class MonthMinutes:
    """The month's meeting minutes against the plan's allowance."""

    used_seconds: int
    limit_minutes: int | None
    resets_at: datetime


@dataclass(frozen=True, slots=True)
class WorkspaceSeat:
    """The account whose plan covers this person, and the plan itself."""

    workspace_name: str
    plan: Plan


@dataclass(frozen=True, slots=True)
class PlansForPerson:
    """The plans to choose from, the person's own one and the currency they pay in."""

    plans: tuple[Plan, ...]
    current: Plan
    currency: Currency
    minutes: MonthMinutes
    # Действующий тариф по времени: платный ли он и до какого момента.
    entitled: EntitlementSnapshot
    # Место в аккаунте: его тариф важнее личного, `None` без аккаунта.
    seat: WorkspaceSeat | None
    # План, чьи лимиты действуют: тариф места, иначе собственный.
    effective: Plan


@dataclass(frozen=True, slots=True)
class TierUse:
    """A tier's tokens this week against the plan's allowance (None: unlimited)."""

    tier: ModelTier
    used: int
    limit: int | None


@dataclass(frozen=True, slots=True)
class ModelUse:
    """A frontier model's tokens this week."""

    provider: str
    model: str
    tokens: int


@dataclass(frozen=True, slots=True)
class WeekUsage:
    """The week's tokens per tier, the packs left and the frontier models used."""

    week_start: datetime
    resets_at: datetime
    tiers: tuple[TierUse, ...]
    packs_left: int
    models: tuple[ModelUse, ...]


class PeopleViews:
    """The person's plans page and usage section."""

    def __init__(
        self,
        transactions: HomeTransactions,
        sources: tuple[EntitlementSnapshots, MinutesMeter, PortDirectory],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        *,
        business: BusinessCalendar,
    ) -> None:
        self._transactions = transactions
        self._snapshots, self._minutes, self._ports = sources
        self._clock = clock
        self._business = business

    async def plans(self, principal: Principal) -> PlansForPerson:
        """The plans on sale with the person's own, priced in their currency, and the minutes."""
        now = self._clock()
        snapshot = await self._snapshots.snapshot(principal.home, principal.user_id)
        catalogue, (country, used) = await asyncio.gather(
            self._catalogue(), self._home_facts(principal, now)
        )
        on_sale = tuple(plan for plan in catalogue if plan.on_sale and not plan.archived)
        current = next((plan for plan in catalogue if plan.slug == snapshot.plan_slug), None)
        if current is None:
            # Снимок назвал тариф, которого нет в каталоге: гадать о тарифе нельзя (inv-3).
            raise EntitlementsUnavailableError
        # The Free plan is an internal fallback, not an offer: never append it to the pricing list.
        listed = on_sale if current in on_sale or current.free else (*on_sale, current)
        seat = await self._seat(principal, snapshot, catalogue)
        if seat is not None and seat.plan not in listed:
            listed = (*listed, seat.plan)
        minutes = MonthMinutes(
            used, snapshot.limits.meeting_minutes_per_month, self._business.month_window(now)[1]
        )
        currency = account_currency(country, russian_home=principal.home is Home.RU)
        effective = current if seat is None else seat.plan
        return PlansForPerson(listed, current, currency, minutes, snapshot, seat, effective)

    async def _seat(
        self, principal: Principal, snapshot: EntitlementSnapshot, catalogue: tuple[Plan, ...]
    ) -> WorkspaceSeat | None:
        """The account seat behind the snapshot, with the account's name."""
        if snapshot.source is not EntitlementSource.WORKSPACE_SEAT or snapshot.workspace_id is None:
            return None
        plan = next((item for item in catalogue if item.slug == snapshot.plan_slug), None)
        if plan is None:
            return None
        reader = self._ports.get(ACCOUNT_READER)
        async with self._transactions.begin(
            TenancyScope(principal.home, principal.user_id), read_only=True
        ) as session:
            account = await reader.account(session, snapshot.workspace_id)
        return WorkspaceSeat(account.name if account is not None else "", plan)

    async def usage(self, principal: Principal) -> WeekUsage:
        """The week's tokens per tier with the plan's allowances, packs and frontier models."""
        now = self._clock()
        snapshot = await self._snapshots.snapshot(principal.home, principal.user_id)
        start, end = self._business.week_window(now)
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            used = await week_tokens(session, principal.user_id, start)
            packs = await packs_left(session, principal.user_id)
            models = await frontier_models(session, principal.user_id, (start, end))
        tiers = tuple(
            TierUse(tier, used.get(tier, 0), snapshot.limits.weekly_tokens[tier])
            for tier in ModelTier
        )
        return WeekUsage(start, end, tiers, packs, models)

    async def _catalogue(self) -> tuple[Plan, ...]:
        statement = select(TariffRecord).order_by(
            TariffRecord.sort_order, TariffRecord.name, TariffRecord.id
        )
        async with self._transactions.begin(CATALOGUE_SCOPE, read_only=True) as session:
            rows = (await session.scalars(statement)).all()
        return tuple(plan_of(row) for row in rows)

    async def _home_facts(self, principal: Principal, now: datetime) -> tuple[str | None, int]:
        scope = TenancyScope(principal.home, principal.user_id)
        async with self._transactions.begin(scope, read_only=True) as session:
            profile = await self._ports.get(ACCOUNT_PROFILE_READER).profile(
                session, principal.user_id
            )
            window = self._business.month_window(now)
            used = await self._minutes.used_in(session, principal.user_id, window)
        return (None if profile is None else profile.country), used


async def week_tokens(
    session: AsyncSession, user_id: UUID, week_start: datetime
) -> Mapping[ModelTier, int]:
    """Tokens per tier counted for the week starting at `week_start`."""
    rows = await session.execute(
        select(TokenUsageRecord.tier, TokenUsageRecord.tokens).where(
            TokenUsageRecord.user_id == user_id,
            TokenUsageRecord.period == WEEK,
            TokenUsageRecord.starts_on == week_start.date(),
        )
    )
    return {ModelTier(tier): int(tokens) for tier, tokens in rows.all()}


async def frontier_models(
    session: AsyncSession, user_id: UUID, window: tuple[datetime, datetime]
) -> tuple[ModelUse, ...]:
    """The frontier models the person used in the window, most tokens first."""
    tokens = func.sum(
        ProviderCost.input_tokens + ProviderCost.output_tokens
        + ProviderCost.input_audio_tokens + ProviderCost.output_audio_tokens
    ).label("tokens")  # fmt: skip
    statement = (
        select(ProviderCost.provider, ProviderCost.model, tokens)
        .where(
            ProviderCost.user_id == user_id,
            ProviderCost.call_class == FRONTIER_CLASS,
            ProviderCost.origin == COUNTED_ORIGIN,
            ProviderCost.created_at >= window[0],
            ProviderCost.created_at < window[1],
        )
        .group_by(ProviderCost.provider, ProviderCost.model)
        .order_by(tokens.desc(), ProviderCost.model)
    )
    rows = (await session.execute(statement)).all()
    return tuple(ModelUse(row.provider, row.model, int(row.tokens)) for row in rows)
