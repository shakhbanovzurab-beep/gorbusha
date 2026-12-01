"""The registration invoice: an authenticated checkout and the signed T-Bank notification."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any, Final, Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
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
from gorbusha.features.billing.infrastructure.tbank import TbankError, TbankPayment
from gorbusha.features.billing.settings import BillingSettings
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    REGISTRATION_ACCOUNTS,
    AccountStatus,
)

MONTH: Final = timedelta(days=30)
PRODUCT: Final = "subscription"
PAID_STATUSES: Final = frozenset({"CONFIRMED"})
FAILED_STATUSES: Final = frozenset(
    {"REJECTED", "CANCELED", "DEADLINE_EXPIRED", "AUTH_FAIL", "CANCELLED"}
)


class PaymentProvider(Protocol):
    """The acquirer as the registration uses it: start a page, verify a notification."""

    async def init(  # noqa: PLR0913
        self,
        order_id: str,
        amount_minor: int,
        description: str,
        *,
        notification_url: str,
        success_url: str,
        fail_url: str,
    ) -> TbankPayment:
        """Create a payment page for the invoice."""
        ...

    def signed(self, payload: dict[str, Any]) -> bool:
        """Whether the notification's token is the provider's over the same fields."""
        ...


@dataclass(frozen=True, slots=True)
class PaymentWiring:
    """What the registration invoice works with, built once per process."""

    transactions: HomeTransactions
    ports: PortDirectory
    outbox: EventOutbox
    ledger: SubscriptionLedger
    settings: BillingSettings
    provider: PaymentProvider | None


@dataclass(frozen=True, slots=True)
class PaymentState:
    """The registration payment as the paying page sees it."""

    status: str
    payment_url: str | None
    amount_minor: int
    currency: str


@dataclass(frozen=True, slots=True)
class PendingPayment:
    """The owner's pending account, waiting for its subscription."""

    account_id: UUID
    kind: str
    status: str
    payment_url: str | None


@dataclass(frozen=True, slots=True)
class Checkout:
    """The provider page to open and the row's order id."""

    payment_url: str
    order_id: str


class RegistrationPayments:
    """Starts the invoice and applies the provider's confirmation."""

    def __init__(self, wiring: PaymentWiring) -> None:
        self._wiring = wiring

    async def checkout(self, principal: Principal, account_id: UUID) -> Checkout:
        """Start one invoice for the owner's pending account."""
        settings = self._wiring.settings
        if self._wiring.provider is None or settings.billing_tbank_notification_url is None:
            raise AppError("payments_unavailable", HTTPStatus.SERVICE_UNAVAILABLE)
        await self._require_pending_owner(principal, account_id)
        plan, amount = await self._plan()
        order_id = new_id().hex
        payment = PaymentRecord(
            id=new_id(),
            user_id=principal.user_id,
            account_id=account_id,
            home=principal.home.value,
            order_id=order_id,
            amount_minor=amount,
            currency=Currency.RUB.value,
            status="pending",
            description=f"Подписка Gorbusha · {plan.slug}",
        )
        async with self._wiring.transactions.begin(TenancyScope(Home.EU)) as session:
            session.add(payment)
        try:
            started = await self._wiring.provider.init(
                order_id,
                amount,
                payment.description,
                notification_url=str(settings.billing_tbank_notification_url),
                success_url=_with_account(
                    str(
                        settings.billing_tbank_success_url
                        or settings.billing_tbank_notification_url
                    ),
                    account_id,
                ),
                fail_url=_with_account(
                    str(settings.billing_tbank_fail_url or settings.billing_tbank_notification_url),
                    account_id,
                ),
            )
        except TbankError as error:
            await self._mark_failed(order_id)
            raise AppError("payments_unavailable", HTTPStatus.SERVICE_UNAVAILABLE) from error
        await self._save_provider(order_id, started)
        return Checkout(started.payment_url, order_id)

    async def pending(self, principal: Principal) -> PendingPayment:
        """The owner's pending account, so a returning person can finish its payment."""
        async with self._wiring.transactions.begin(
            TenancyScope(principal.home, principal.user_id), read_only=True
        ) as session:
            memberships = await self._wiring.ports.get(ACCOUNT_READER).memberships(
                session, principal.user_id
            )
        waiting = [
            membership
            for membership in memberships
            if membership.is_owner and membership.status is AccountStatus.PENDING
        ]
        if not waiting:
            raise AppError("payment_not_found", HTTPStatus.NOT_FOUND)
        account = waiting[-1]
        try:
            state = await self.status(principal, account.org_id)
        except AppError:
            state = PaymentState("pending", None, 0, Currency.RUB.value)
        payment_url = state.payment_url if state.status == "pending" else None
        return PendingPayment(account.org_id, account.kind.value, state.status, payment_url)

    async def status(self, principal: Principal, account_id: UUID) -> PaymentState:
        """The latest invoice of the owner's account."""
        await self._require_owner(principal, account_id)
        async with self._wiring.transactions.begin(
            TenancyScope(Home.EU), read_only=True
        ) as session:
            payment = await session.scalar(
                select(PaymentRecord)
                .where(
                    PaymentRecord.user_id == principal.user_id,
                    PaymentRecord.account_id == account_id,
                )
                .order_by(PaymentRecord.created_at.desc())
            )
        if payment is None:
            raise AppError("payment_not_found", HTTPStatus.NOT_FOUND)
        return PaymentState(
            payment.status, payment.payment_url, payment.amount_minor, payment.currency
        )

    async def notified(self, payload: dict[str, Any]) -> None:
        """Apply a signed notification; a repeated delivery changes nothing more."""
        provider = self._wiring.provider
        if provider is None or not provider.signed(payload):
            raise AppError("payment_notification_invalid", HTTPStatus.FORBIDDEN)
        order_id = str(payload.get("OrderId") or "")
        status = str(payload.get("Status") or "").upper()
        if not order_id:
            raise AppError("payment_notification_invalid", HTTPStatus.BAD_REQUEST)
        async with self._wiring.transactions.begin(TenancyScope(Home.EU)) as session:
            payment = await session.scalar(
                select(PaymentRecord).where(PaymentRecord.order_id == order_id).with_for_update()
            )
            if payment is None:
                raise AppError("payment_not_found", HTTPStatus.NOT_FOUND)
            if payment.status == "paid":
                return
            if status in FAILED_STATUSES:
                payment.status = "failed"
                payment.updated_at = datetime.now(UTC)
                return
            if status not in PAID_STATUSES:
                return
            if int(payload.get("Amount") or 0) != payment.amount_minor:
                raise AppError("payment_amount_mismatch", HTTPStatus.CONFLICT)
        await self._apply(payment)
        await self._mark_paid(payment.id)

    async def _apply(self, payment: PaymentRecord) -> None:
        """Give the paid account its plan and subscription, idempotently."""
        plan, _ = await self._plan()
        now = datetime.now(UTC)
        home = Home(payment.home)
        async with self._wiring.transactions.begin(TenancyScope(home, payment.user_id)) as session:
            await self._wiring.ledger.record(
                session,
                payment.user_id,
                SubscriptionTerms(
                    plan=PlanRef(plan.id, plan.slug),
                    billing_period=BillingPeriod.MONTH,
                    started_at=now,
                    expires_at=now + MONTH,
                ),
            )
            await self._wiring.outbox.add(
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
        await self._wiring.ports.get(REGISTRATION_ACCOUNTS).activate(
            home, payment.user_id, payment.account_id, plan.id
        )

    async def _require_pending_owner(self, principal: Principal, account_id: UUID) -> None:
        """The person owns the account and it waits for its subscription."""
        account = await self._require_owner(principal, account_id)
        if account is not AccountStatus.PENDING:
            raise AppError("account_already_active", HTTPStatus.CONFLICT)

    async def _require_owner(self, principal: Principal, account_id: UUID) -> AccountStatus:
        async with self._wiring.transactions.begin(
            TenancyScope(principal.home, principal.user_id), read_only=True
        ) as session:
            memberships = await self._wiring.ports.get(ACCOUNT_READER).memberships(
                session, principal.user_id
            )
            account = await self._wiring.ports.get(ACCOUNT_READER).account(session, account_id)
        owned = next(
            (
                membership
                for membership in memberships
                if membership.org_id == account_id and membership.is_owner
            ),
            None,
        )
        if owned is None or account is None:
            raise AppError("account_forbidden", HTTPStatus.FORBIDDEN)
        return account.status

    async def _plan(self) -> tuple[TariffRecord, int]:
        settings = self._wiring.settings
        async with self._wiring.transactions.begin(
            TenancyScope(Home.EU), read_only=True
        ) as session:
            plan = await session.scalar(
                select(TariffRecord).where(
                    TariffRecord.slug == settings.billing_registration_plan_slug
                )
            )
        if plan is None or not plan.is_active or plan.archived_at is not None:
            raise AppError("payments_unavailable", HTTPStatus.SERVICE_UNAVAILABLE)
        amount = plan.price_month_rub
        if amount != settings.billing_registration_amount_minor:
            raise AppError("payments_unavailable", HTTPStatus.SERVICE_UNAVAILABLE)
        return plan, amount

    async def _save_provider(self, order_id: str, started: TbankPayment) -> None:
        async with self._wiring.transactions.begin(TenancyScope(Home.EU)) as session:
            payment = await self._payment(session, order_id)
            if payment is not None:
                payment.payment_id = started.payment_id
                payment.payment_url = started.payment_url
                payment.updated_at = datetime.now(UTC)

    async def _mark_failed(self, order_id: str) -> None:
        async with self._wiring.transactions.begin(TenancyScope(Home.EU)) as session:
            payment = await self._payment(session, order_id)
            if payment is not None:
                payment.status = "failed"
                payment.updated_at = datetime.now(UTC)

    async def _mark_paid(self, payment_id: UUID) -> None:
        async with self._wiring.transactions.begin(TenancyScope(Home.EU)) as session:
            payment = await session.get(PaymentRecord, payment_id, with_for_update=True)
            if payment is not None and payment.status != "paid":
                now = datetime.now(UTC)
                payment.status = "paid"
                payment.paid_at = now
                payment.updated_at = now

    async def _payment(self, session: AsyncSession, order_id: str) -> PaymentRecord | None:
        return await session.scalar(select(PaymentRecord).where(PaymentRecord.order_id == order_id))


def _with_account(url: str, account_id: UUID) -> str:
    """The return page keeps the account it belongs to in its query."""
    parts = urlsplit(url)
    query = [(name, value) for name, value in parse_qsl(parts.query) if name != "account_id"]
    query.append(("account_id", str(account_id)))
    return urlunsplit(parts._replace(query=urlencode(query)))
