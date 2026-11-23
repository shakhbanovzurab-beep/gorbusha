"""Sending a webhook delivery: SSRF, HMAC, retries and the delivery row (G5.5).

A delivery is signed with the endpoint's secret over `<t>.<body>`; the receiver rejects an
old timestamp. The worker never follows redirects. A failed attempt stays pending with the
next time (5 s doubling to 120 s, three attempts) and the endpoint's failure count grows;
the dispatcher queues the rows that are due, so a dead worker leaves no lost delivery.
"""

import hashlib
import hmac
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import structlog
from sqlalchemy import select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.api_access.application.tasks import DELIVER_WEBHOOK, WebhookPayload
from gorbusha.features.api_access.infrastructure.records import (
    WebhookDeliveryRecord,
    WebhookEndpointRecord,
)
from gorbusha.features.api_access.infrastructure.secrets import SecretBox
from gorbusha.features.api_access.infrastructure.ssrf import WebhookGuard

MAX_ATTEMPTS = 3
FIRST_DELAY = timedelta(seconds=5)
MAX_DELAY = timedelta(seconds=120)
BATCH = 100
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class DeliveryParts:
    """What a delivery reads and sends with."""

    transactions: HomeTransactions
    guard: WebhookGuard
    secrets: SecretBox
    client: httpx.AsyncClient
    tasks: TaskSender


@dataclass(frozen=True, slots=True)
class Settlement:
    """One attempt's outcome as the delivery row stores it."""

    delivery_id: UUID
    failed: bool
    response_status: int | None = None
    duration: int = 0
    error: str | None = None


class WebhookDeliveries:
    """Queues due deliveries and performs one signed attempt."""

    def __init__(
        self,
        parts: DeliveryParts,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = parts.transactions
        self._guard = parts.guard
        self._secrets = parts.secrets
        self._client = parts.client
        self._tasks = parts.tasks
        self._clock = clock

    async def dispatch(self, home: Home) -> int:
        """Queue the pending rows whose next attempt has come."""
        now = self._clock()
        async with self._transactions.begin(
            TenancyScope(home), read_only=True, sweep=True
        ) as session:
            rows = (
                await session.execute(
                    select(
                        WebhookDeliveryRecord.id,
                        WebhookDeliveryRecord.account_id,
                    )
                    .where(
                        WebhookDeliveryRecord.status == "pending",
                        (WebhookDeliveryRecord.next_attempt_at.is_(None))
                        | (WebhookDeliveryRecord.next_attempt_at <= now),
                    )
                    .order_by(WebhookDeliveryRecord.next_attempt_at)
                    .limit(BATCH)
                )
            ).all()
        for delivery_id, account_id in rows:
            await self._queue(home, account_id, delivery_id)
        return len(rows)

    async def deliver(self, home: Home, account_id: UUID, delivery_id: UUID) -> None:
        """One attempt; a repeat of a delivered row changes nothing."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            delivery = await session.get(WebhookDeliveryRecord, delivery_id)
            if delivery is None or delivery.status == "delivered":
                return
            endpoint = await session.get(WebhookEndpointRecord, delivery.endpoint_id)
        if endpoint is None:
            await self._settle(
                home,
                account_id,
                Settlement(delivery_id, failed=True, error="webhook_not_found"),
            )
            return
        started = time.perf_counter()
        status, response_status, error = await self._attempt(endpoint, delivery)
        duration = round((time.perf_counter() - started) * 1000)
        await self._settle(
            home,
            account_id,
            Settlement(
                delivery_id,
                failed=status != "delivered",
                response_status=response_status,
                duration=duration,
                error=error,
            ),
        )

    async def _attempt(
        self, endpoint: WebhookEndpointRecord, delivery: WebhookDeliveryRecord
    ) -> tuple[str, int | None, str | None]:
        try:
            await self._guard.check(endpoint.url)
            secret = self._secrets.decrypt(endpoint.secret_ciphertext)
            body = json.dumps(
                delivery.payload,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            )
            stamp = int(time.time())
            signature = hmac.new(
                secret.encode(), f"{stamp}.{body}".encode(), hashlib.sha256
            ).hexdigest()
            response = await self._client.post(
                endpoint.url,
                content=body.encode(),
                headers={
                    "content-type": "application/json",
                    "x-gorbusha-event": delivery.event,
                    "x-gorbusha-delivery": str(delivery.id),
                    "x-gorbusha-signature": f"t={stamp},v1={signature}",
                },
                follow_redirects=False,
            )
        except Exception as failure:  # noqa: BLE001 - every failure is a delivery outcome
            code = getattr(failure, "code", "webhook_failed")
            return "failed", None, str(code)[:120]
        if 200 <= response.status_code < 300:
            return "delivered", response.status_code, None
        return "failed", response.status_code, f"http_{response.status_code}"

    async def _settle(self, home: Home, account_id: UUID, settlement: Settlement) -> None:
        now = self._clock()
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            delivery = await session.get(
                WebhookDeliveryRecord, settlement.delivery_id, with_for_update=True
            )
            if delivery is None:
                return
            delivery.attempts += 1
            delivery.response_status = settlement.response_status
            delivery.duration_ms = settlement.duration
            delivery.error = settlement.error
            if not settlement.failed:
                delivery.status = "delivered"
                delivery.next_attempt_at = None
            elif delivery.attempts >= MAX_ATTEMPTS:
                delivery.status = "failed"
                delivery.next_attempt_at = None
            else:
                delivery.status = "pending"
                delay = min(FIRST_DELAY * (1 << (delivery.attempts - 1)), MAX_DELAY)
                delivery.next_attempt_at = now + delay
            endpoint = await session.get(
                WebhookEndpointRecord, delivery.endpoint_id, with_for_update=True
            )
            if endpoint is not None:
                endpoint.last_delivery_at = now
                endpoint.failure_count = 0 if not settlement.failed else endpoint.failure_count + 1
        if settlement.failed:
            log.info(
                "Доставка вебхука не удалась",
                delivery_id=str(settlement.delivery_id),
                error=settlement.error,
            )

    async def _queue(self, home: Home, account_id: UUID, delivery_id: UUID) -> None:
        now = self._clock()
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            delivery = await session.get(WebhookDeliveryRecord, delivery_id, with_for_update=True)
            if delivery is None or delivery.status != "pending":
                return
            delivery.next_attempt_at = now + timedelta(minutes=2)
        await self._tasks.send(
            DELIVER_WEBHOOK,
            WebhookPayload(home=home, account_id=account_id, delivery_id=delivery_id),
        )
