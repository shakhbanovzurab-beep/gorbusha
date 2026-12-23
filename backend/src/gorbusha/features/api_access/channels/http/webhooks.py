"""Webhook endpoints of one account (G5.5)."""

from datetime import datetime
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.access import ApiAccess
from gorbusha.features.api_access.application.webhooks import DeliveryFacts, WebhookFacts, Webhooks
from gorbusha.features.api_access.channels.http.access import require_team
from gorbusha.features.api_access.domain.keys import WebhookEvent


class WebhookDraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: Annotated[str, Field(min_length=1, max_length=2048)]
    description: Annotated[str, Field(max_length=300)] = ""
    events: Annotated[list[WebhookEvent], Field(min_length=1, max_length=10)]


class WebhookPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    events: Annotated[list[WebhookEvent] | None, Field(min_length=1, max_length=10)] = None


class WebhookOut(BaseModel):
    id: UUID
    url: str
    description: str
    events: list[str]
    enabled: bool
    secret_prefix: str
    created_at: datetime
    last_delivery_at: datetime | None
    failure_count: int
    secret: str | None = None


class DeliveryOut(BaseModel):
    id: UUID
    endpoint_id: UUID
    event: str
    at: datetime
    status: str
    response_status: int | None
    duration_ms: int
    attempts: int
    error: str | None


def webhook_out(facts: WebhookFacts) -> WebhookOut:
    return WebhookOut(
        id=facts.id,
        url=facts.url,
        description=facts.description,
        events=list(facts.events),
        enabled=facts.enabled,
        secret_prefix=facts.secret_prefix,
        created_at=facts.created_at,
        last_delivery_at=facts.last_delivery_at,
        failure_count=facts.failure_count,
        secret=facts.secret,
    )


def delivery_out(facts: DeliveryFacts) -> DeliveryOut:
    return DeliveryOut(
        id=facts.id,
        endpoint_id=facts.endpoint_id,
        event=facts.event,
        at=facts.at,
        status=facts.status,
        response_status=facts.response_status,
        duration_ms=facts.duration_ms,
        attempts=facts.attempts,
        error=facts.error,
    )


def build_webhooks_router(
    webhooks: Webhooks, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    router = APIRouter(prefix="/v1/api-access/{account}/webhooks", tags=["api-access"])
    dependency = require_team(transactions, ports)

    @router.get("")
    async def list_webhooks(
        access: Annotated[ApiAccess, Depends(dependency)],
    ) -> list[WebhookOut]:
        return [webhook_out(item) for item in await webhooks.all(access)]

    @router.post("", status_code=HTTPStatus.CREATED)
    async def create_webhook(
        access: Annotated[ApiAccess, Depends(dependency)], body: WebhookDraftIn
    ) -> WebhookOut:
        facts = await webhooks.create(
            access,
            url=body.url,
            description=body.description,
            events=body.events,
        )
        return webhook_out(facts)

    @router.patch("/{endpoint_id}")
    async def update_webhook(
        access: Annotated[ApiAccess, Depends(dependency)],
        endpoint_id: UUID,
        body: WebhookPatchIn,
    ) -> WebhookOut:
        return webhook_out(
            await webhooks.update(access, endpoint_id, enabled=body.enabled, events=body.events)
        )

    @router.delete("/{endpoint_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_webhook(
        access: Annotated[ApiAccess, Depends(dependency)], endpoint_id: UUID
    ) -> Response:
        await webhooks.delete(access, endpoint_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @router.post("/{endpoint_id}/test")
    async def test_webhook(
        access: Annotated[ApiAccess, Depends(dependency)], endpoint_id: UUID
    ) -> DeliveryOut:
        return delivery_out(await webhooks.test(access, endpoint_id))

    @router.get("/{endpoint_id}/deliveries")
    async def deliveries(
        access: Annotated[ApiAccess, Depends(dependency)], endpoint_id: UUID
    ) -> list[DeliveryOut]:
        return [delivery_out(item) for item in await webhooks.deliveries(access, endpoint_id)]

    return router
