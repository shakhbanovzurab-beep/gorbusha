"""Webhook endpoints and their delivery history (G5.5)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.domain.keys import WebhookEvent
from gorbusha.features.api_access.infrastructure.records import (
    WebhookDeliveryRecord,
    WebhookEndpointRecord,
)
from gorbusha.features.api_access.infrastructure.secrets import SecretBox
from gorbusha.features.api_access.infrastructure.ssrf import WebhookGuard

MAX_EVENTS = 10


@dataclass(frozen=True, slots=True)
class WebhookFacts:
    id: UUID
    url: str
    description: str
    events: tuple[str, ...]
    enabled: bool
    secret_prefix: str
    created_at: datetime
    last_delivery_at: datetime | None
    failure_count: int
    secret: str | None = None


@dataclass(frozen=True, slots=True)
class DeliveryFacts:
    id: UUID
    endpoint_id: UUID
    event: str
    at: datetime
    status: str
    response_status: int | None
    duration_ms: int
    attempts: int
    error: str | None


class Webhooks:
    """The account's endpoints; the bytes are secrets only at creation."""

    def __init__(
        self,
        transactions: HomeTransactions,
        guard: WebhookGuard,
        secrets: SecretBox,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._guard = guard
        self._secrets = secrets
        self._clock = clock

    async def all(self, access: ApiAccess) -> tuple[WebhookFacts, ...]:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(WebhookEndpointRecord)
                    .where(WebhookEndpointRecord.account_id == access.account_id)
                    .order_by(WebhookEndpointRecord.created_at.desc())
                )
            )
        return tuple(_endpoint(row) for row in rows)

    async def create(
        self,
        access: ApiAccess,
        *,
        url: str,
        description: str,
        events: list[WebhookEvent],
    ) -> WebhookFacts:
        checked = await self._guard.check(url)
        chosen = _events(events)
        secret, ciphertext, prefix = self._secrets.new()
        now = self._clock()
        record = WebhookEndpointRecord(
            id=new_id(),
            account_id=access.account_id,
            url=checked,
            description=description.strip(),
            events=list(chosen),
            secret_ciphertext=ciphertext,
            secret_prefix=prefix,
            created_at=now,
        )
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            session.add(record)
        return _endpoint(record, secret=secret)

    async def update(
        self,
        access: ApiAccess,
        endpoint_id: UUID,
        *,
        enabled: bool | None = None,
        events: list[WebhookEvent] | None = None,
    ) -> WebhookFacts:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            record = await _endpoint_record(session, access.account_id, endpoint_id, lock=True)
            if enabled is not None:
                record.enabled = enabled
            if events is not None:
                record.events = list(_events(events))
        return _endpoint(record)

    async def delete(self, access: ApiAccess, endpoint_id: UUID) -> None:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            record = await _endpoint_record(session, access.account_id, endpoint_id, lock=True)
            await session.delete(record)

    async def deliveries(self, access: ApiAccess, endpoint_id: UUID) -> tuple[DeliveryFacts, ...]:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id), read_only=True
        ) as session:
            await _endpoint_record(session, access.account_id, endpoint_id)
            rows = list(
                await session.scalars(
                    select(WebhookDeliveryRecord)
                    .where(WebhookDeliveryRecord.endpoint_id == endpoint_id)
                    .order_by(WebhookDeliveryRecord.at.desc())
                    .limit(50)
                )
            )
        return tuple(_delivery(row) for row in rows)

    async def test(self, access: ApiAccess, endpoint_id: UUID) -> DeliveryFacts:
        """Queue one test delivery to this endpoint; the dispatcher sends it."""
        now = self._clock()
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            endpoint = await _endpoint_record(session, access.account_id, endpoint_id)
            event = endpoint.events[0] if endpoint.events else WebhookEvent.ORDER_CREATED.value
            delivery = WebhookDeliveryRecord(
                id=new_id(),
                account_id=access.account_id,
                endpoint_id=endpoint_id,
                event=event,
                payload={"test": True},
                at=now,
                status="pending",
                next_attempt_at=now,
            )
            session.add(delivery)
        return _delivery(delivery)


async def _endpoint_record(
    session: AsyncSession, account_id: UUID, endpoint_id: UUID, *, lock: bool = False
) -> WebhookEndpointRecord:
    statement = select(WebhookEndpointRecord).where(
        WebhookEndpointRecord.id == endpoint_id,
        WebhookEndpointRecord.account_id == account_id,
    )
    if lock:
        statement = statement.with_for_update()
    record = await session.scalar(statement)
    if record is None:
        raise AppError("webhook_not_found", HTTPStatus.NOT_FOUND)
    return record


def _events(events: list[WebhookEvent]) -> frozenset[str]:
    chosen = frozenset(event.value for event in events)
    if not chosen or len(chosen) > MAX_EVENTS:
        raise AppError("webhook_events_required", HTTPStatus.UNPROCESSABLE_ENTITY)
    return chosen


def _endpoint(record: WebhookEndpointRecord, secret: str | None = None) -> WebhookFacts:
    return WebhookFacts(
        id=record.id,
        url=record.url,
        description=record.description,
        events=tuple(record.events),
        enabled=record.enabled,
        secret_prefix=record.secret_prefix,
        created_at=record.created_at,
        last_delivery_at=record.last_delivery_at,
        failure_count=record.failure_count,
        secret=secret,
    )


def _delivery(record: WebhookDeliveryRecord) -> DeliveryFacts:
    return DeliveryFacts(
        id=record.id,
        endpoint_id=record.endpoint_id,
        event=record.event,
        at=record.at,
        status=record.status,
        response_status=record.response_status,
        duration_ms=record.duration_ms,
        attempts=record.attempts,
        error=record.error,
    )
