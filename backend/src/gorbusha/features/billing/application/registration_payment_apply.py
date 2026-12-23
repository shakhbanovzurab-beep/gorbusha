"""Applying one paid registration invoice once: subscription, event and activation.

`PaymentWiring` is what the invoice works with, from its checkout to this step.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any, Final, Protocol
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
from gorbusha.features.billing.infrastructure.tbank import Invoice, TbankPayment
from gorbusha.features.billing.settings import BillingSettings
from gorbusha.features.workspaces.contracts import REGISTRATION_ACCOUNTS

MONTH: Final = timedelta(days=30)
PRODUCT: Final = "subscription"
PAYMENT_EFFECT: Final = EffectScope("billing.registration_payment", timedelta(days=90))


class PaymentProvider(Protocol):
    """The acquirer as the registration uses it: start a page, verify a notification."""

    async def init(self, invoice: Invoice) -> TbankPayment:
        """Create a payment page for the invoice."""
        ...

    def signed(self, payload: dict[str, Any]) -> bool:
        """Whether the notification's token is the provider's over the same fields."""
        ...


@dataclass(frozen=True, slots=True)
class PaymentWiring:
    """What the registration invoice works with, built once per process."""

    transactions: Transactions
    ports: PortDirectory
    outbox: EventOutbox
    ledger: SubscriptionLedger
    effects: EffectLedger
    settings: BillingSettings
    provider: PaymentProvider | None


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


async def apply_paid(wiring: PaymentWiring, payment: PaymentRecord) -> None:
    """Give the paid account its plan once per payment, safe under redelivery or retry."""
    now = datetime.now(UTC)
    async with wiring.transactions.begin(TenancyScope(payment.user_id)) as session:

        async def record() -> PaymentApplied:
            plan, _ = await load_plan(session, wiring.settings)
            version = await wiring.ledger.record(
                session,
                payment.user_id,
                SubscriptionTerms(
                    plan=PlanRef(plan.id, plan.slug),
                    billing_period=BillingPeriod.MONTH,
                    started_at=now,
                    expires_at=now + MONTH,
                ),
            )
            await wiring.outbox.add(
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

        applied = await wiring.effects.once(
            session,
            EffectKey(PAYMENT_EFFECT, str(payment.id)),
            PaymentApplied,
            record,
        )
    await wiring.ports.get(REGISTRATION_ACCOUNTS).activate(
        payment.user_id, payment.account_id, applied.outcome.plan_id
    )
