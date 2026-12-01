"""The registration invoice's routes and the acquirer's notification (billing step 8)."""

from datetime import timedelta
from typing import Annotated, Any, Final
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict

from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.web.rate_limit import rate_limited
from gorbusha.features.billing.application.registration_payments import (
    Checkout,
    PaymentState,
    PendingPayment,
    RegistrationPayments,
)
from gorbusha.features.identity.contracts import Principal, bearer_principal

CHECKOUT_LIMIT: Final = RateLimit("billing.registration_checkout", 10, timedelta(minutes=1), 10)
STATUS_LIMIT: Final = RateLimit("billing.registration_payment", 60, timedelta(minutes=1), 60)


class CheckoutRequest(BaseModel):
    """The pending account the person pays for."""

    model_config = ConfigDict(extra="forbid")

    account_id: UUID


class CheckoutResponse(BaseModel):
    """The provider page to open and the invoice's order id."""

    payment_url: str
    order_id: str


class PendingView(BaseModel):
    """The pending account a returning person finishes paying for."""

    account_id: UUID
    kind: str
    status: str
    payment_url: str | None


class PaymentView(BaseModel):
    """The latest invoice of the account."""

    status: str
    payment_url: str | None
    amount_minor: int
    currency: str


def build_registration_payments_router(
    payments: RegistrationPayments,
    ports: PortDirectory,
    limiter: RateLimiter,
) -> APIRouter:
    """The authenticated checkout and status, and the open signed notification."""
    router = APIRouter(prefix="/v1/billing", tags=["billing"])
    signed_in = bearer_principal(ports)

    @router.post(
        "/registration/checkout",
        dependencies=[Depends(rate_limited(limiter, CHECKOUT_LIMIT))],
    )
    async def checkout(
        body: CheckoutRequest, principal: Annotated[Principal, Depends(signed_in)]
    ) -> CheckoutResponse:
        """Start the subscription invoice for the owner's pending account."""
        started = await payments.checkout(principal, body.account_id)
        return _checkout(started)

    @router.get(
        "/registration/pending",
        dependencies=[Depends(rate_limited(limiter, STATUS_LIMIT))],
    )
    async def pending(
        principal: Annotated[Principal, Depends(signed_in)],
    ) -> PendingView:
        """The owner's pending account, or 404 when every account is paid."""
        waiting = await payments.pending(principal)
        return _pending(waiting)

    @router.get(
        "/registration/payment",
        dependencies=[Depends(rate_limited(limiter, STATUS_LIMIT))],
    )
    async def payment(
        principal: Annotated[Principal, Depends(signed_in)],
        account_id: Annotated[UUID, Query()],
    ) -> PaymentView:
        """The latest invoice of the owner's account."""
        state = await payments.status(principal, account_id)
        return _payment(state)

    @router.post("/tbank/notification")
    async def notification(payload: dict[str, Any]) -> Response:
        """Apply T-Bank's signed notification and answer the plain `OK` it expects."""
        await payments.notified(payload)
        return Response(content="OK", media_type="text/plain")

    return router


def _checkout(started: Checkout) -> CheckoutResponse:
    return CheckoutResponse(payment_url=started.payment_url, order_id=started.order_id)


def _pending(waiting: PendingPayment) -> PendingView:
    return PendingView(
        account_id=waiting.account_id,
        kind=waiting.kind,
        status=waiting.status,
        payment_url=waiting.payment_url,
    )


def _payment(state: PaymentState) -> PaymentView:
    return PaymentView(
        status=state.status,
        payment_url=state.payment_url,
        amount_minor=state.amount_minor,
        currency=state.currency,
    )
