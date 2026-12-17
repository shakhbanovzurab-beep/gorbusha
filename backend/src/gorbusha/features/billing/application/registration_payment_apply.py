"""Applying one paid registration invoice once: subscription, event and activation."""

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Final
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.ledger import EffectKey, EffectLedger, EffectScope
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.application.subscription_ledger import (
    PlanRef,
    SubscriptionLedger,
    SubscriptionTerms,
)
from gorbusha.features.billing.contracts.events import PaymentSucceeded
from gorbusha.features.billing.domain.money import Currency
from gorbusha.features.billing.domain.plans import BillingPeriod
from gorbusha.features.billing.infrastructure.payment_records import PaymentRecord
from gorbusha.features.billing.infrastructure.plan_records import TariffRecord
from gorbusha.features.billing.settings import BillingSettings
from gorbusha.features.workspaces.contracts import REGISTRATION_ACCOUNTS

MONTH: Final = timedelta(days=30)
PRODUCT: Final = "subscription"
PAYMENT_EFFECT: Final = EffectScope("billing.registration_payment", timedelta(days=90))


class PaymentApplied(BaseModel):
    """The subscription change one payment applied, stored once under its effect key."""

    plan_id: UUID
    version: int


async def load_plan(session: AsyncSession, settings: BillingSettings) -> tuple[TariffRecord, int]:
    """The active registration plan and its expected price."""
    plan = await session.scalar(
        select(TariffRecord).where(TariffRecord.slug == settings.billing_registration_plan_slug)
    )
    if plan is None or not plan.is_active or plan.archived_at is not None:
        raise AppError("payments_unavailable", HTTPStatus.SERVICE_UNAVAILABLE)
    amount = plan.price_month_rub
    if amount != settings.billing_registration_amount_minor:
        raise AppError("payments_unavailable", HTTPStatus.SERVICE_UNAVAILABLE)
    return plan, amount


async def apply_paid(  # noqa: PLR0913, PLR0917 — the invoice's collaborators
    transactions: Transactions,
    ports: PortDirectory,
    outbox: EventOutbox,
    ledger: SubscriptionLedger,
    effects: EffectLedger,
    settings: BillingSettings,
    payment: PaymentRecord,
) -> None:
    """Give the paid account its plan once per payment, safe under redelivery or retry."""
    now = datetime.now(UTC)
    async with transactions.begin(TenancyScope(payment.user_id)) as session:

        async def record() -> PaymentApplied:
            plan, _ = await load_plan(session, settings)
            version = await ledger.record(
                session,
                payment.user_id,
                SubscriptionTerms(
                    plan=PlanRef(plan.id, plan.slug),
                    billing_period=BillingPeriod.MONTH,
                    started_at=now,
                    expires_at=now + MONTH,
                ),
            )
            await outbox.add(
                session,
                PaymentSucceeded(
                    transaction_id=payment.id,
                    user_id=payment.user_id,
                    org_id=payment.account_id,
                    amount_minor=payment.amount_minor,
                    currency=Currency(payment.currency),
                    product=PRODUCT,
                ),
            )
            return PaymentApplied(plan_id=plan.id, version=version)

        applied = await effects.once(
            session,
            EffectKey(PAYMENT_EFFECT, str(payment.id)),
            PaymentApplied,
            record,
        )
    await ports.get(REGISTRATION_ACCOUNTS).activate(
        payment.user_id, payment.account_id, applied.outcome.plan_id
    )
