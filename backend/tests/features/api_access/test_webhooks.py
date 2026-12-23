"""Endpoint secrets, SSRF, signatures and retry rows (G5.5)."""

import hashlib
import hmac
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import cast

import httpx
import pytest
from cryptography.fernet import Fernet
from httpcore import ConnectError
from pydantic import SecretStr

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.events.subscriptions import ReceivedEvent
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.api_access.application.deliveries import DeliveryParts, WebhookDeliveries
from gorbusha.features.api_access.application.webhook_events import WebhookEvents
from gorbusha.features.api_access.application.webhooks import Webhooks
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.domain.keys import WebhookEvent
from gorbusha.features.api_access.infrastructure.records import WebhookDeliveryRecord
from gorbusha.features.api_access.infrastructure.secrets import SecretBox
from gorbusha.features.api_access.infrastructure.ssrf import PublicNetworkBackend, WebhookGuard
from gorbusha.features.catalog.contracts.events import PriceChanged
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG, OpenCatalog
from gorbusha.features.workspaces.contracts import AccountKind, Viewer
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

NOW = datetime(2026, 11, 23, 12, tzinfo=UTC)


async def public(host: str, port: int) -> Sequence[str]:
    del host, port
    return ("93.184.216.34",)


async def private(host: str, port: int) -> Sequence[str]:
    del host, port
    return ("127.0.0.1",)


def access(org: uuid.UUID, user: uuid.UUID) -> ApiAccess:
    return ApiAccess(
        org,
        user,
        AccountKind.SUPPLIER,
        Viewer(user_id=user, account_id=org),
    )


def box() -> SecretBox:
    return SecretBox(FernetKeyRing(SecretStr(Fernet.generate_key().decode())))


def webhooks(db: DatabaseAccess, guard: WebhookGuard, secrets: SecretBox) -> Webhooks:
    return Webhooks(db.transactions, guard, secrets, clock=lambda: NOW)


async def test_a_secret_is_shown_once_and_a_private_url_is_refused(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org, user = uuid.uuid4(), uuid.uuid4()
    secrets = box()
    service = webhooks(db, WebhookGuard(resolver=public), secrets)

    created = await service.create(
        access(org, user),
        url="https://hooks.example.com/gorbusha",
        description="ERP",
        events=[WebhookEvent.ORDER_CREATED],
    )
    listed = await service.all(access(org, user))
    with pytest.raises(AppError) as refused:
        await webhooks(db, WebhookGuard(resolver=private), secrets).create(
            access(org, user),
            url="https://127.0.0.1/hook",
            description="",
            events=[WebhookEvent.ORDER_CREATED],
        )

    assert created.secret is not None
    assert created.secret.startswith("whsec_")
    assert listed[0].secret is None
    assert listed[0].secret_prefix == f"{created.secret[:12]}…"
    assert refused.value.code == "webhook_url_private"


async def test_the_ssrf_guard_refuses_http_credentials_and_private_answers() -> None:
    guard = WebhookGuard(resolver=public)

    assert await guard.check("https://hooks.example.com") == "https://hooks.example.com"
    for url in (
        "http://hooks.example.com",
        "https://user:pass@hooks.example.com",
    ):
        with pytest.raises(AppError) as refused:
            await guard.check(url)
        assert refused.value.code == "webhook_url_invalid"
    with pytest.raises(AppError) as loopback:
        await guard.check("https://127.0.0.1/hook")
    assert loopback.value.code == "webhook_url_private"
    with pytest.raises(AppError) as private_refusal:
        await WebhookGuard(resolver=private).check("https://hooks.example.com")
    assert private_refusal.value.code == "webhook_url_private"


async def test_the_network_backend_refuses_non_public_resolution_at_connect_time(
    tmp_path: Path,
) -> None:
    mixed = PublicNetworkBackend(resolver=_mixed)
    refused = PublicNetworkBackend(resolver=private)

    for backend in (refused, mixed):
        with pytest.raises(AppError) as error:
            await backend.connect_tcp("hooks.example.com", 443)
        assert error.value.code == "webhook_url_private"
    with pytest.raises(ConnectError):
        await refused.connect_unix_socket(str(tmp_path / "hooks.sock"))


async def _mixed(host: str, port: int) -> Sequence[str]:
    del host, port
    return ("93.184.216.34", "127.0.0.1")


async def test_a_delivery_is_signed_and_retried(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org, user = uuid.uuid4(), uuid.uuid4()
    secrets = box()
    service = webhooks(db, WebhookGuard(resolver=public), secrets)
    created = await service.create(
        access(org, user),
        url="https://hooks.example.com/gorbusha",
        description="",
        events=[WebhookEvent.ORDER_CREATED],
    )
    assert created.secret is not None
    secret = created.secret
    delivery = await service.test(access(org, user), created.id)
    attempts = 0
    seen: list[tuple[str, str]] = []

    def receive(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        body = request.content.decode()
        signature = request.headers["x-gorbusha-signature"]
        stamp = signature.split(",")[0].removeprefix("t=")
        expected = hmac.new(secret.encode(), f"{stamp}.{body}".encode(), hashlib.sha256).hexdigest()
        seen.append((request.headers["x-gorbusha-event"], signature))
        assert signature.endswith(f"v1={expected}")
        return httpx.Response(500 if attempts == 1 else 200)

    tasks = Tasks()
    client = httpx.AsyncClient(transport=httpx.MockTransport(receive))
    deliveries = WebhookDeliveries(
        DeliveryParts(
            db.transactions,
            WebhookGuard(resolver=public),
            secrets,
            client,
            cast("TaskSender", tasks),
        ),
        clock=lambda: NOW,
    )
    try:
        await deliveries.deliver(org, delivery.id)
        first = await _delivery(db, org, delivery.id)
        await deliveries.deliver(org, delivery.id)
        second = await _delivery(db, org, delivery.id)
        # Брокер доставляет задачу «хотя бы раз»: повтор после успеха ничего не отправляет.
        await deliveries.deliver(org, delivery.id)
    finally:
        await client.aclose()

    assert first is not None
    assert second is not None
    assert (first.status, first.attempts, first.response_status) == ("pending", 1, 500)
    assert attempts == 2, "a repeated task for a settled delivery must not call the client again"
    assert (second.status, second.attempts, second.response_status) == (
        "delivered",
        2,
        200,
    )
    assert seen[0][0] == "order.created"


async def test_a_delivery_that_failed_for_good_is_not_tried_a_fourth_time(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org, user = uuid.uuid4(), uuid.uuid4()
    secrets = box()
    guard = WebhookGuard(resolver=public)
    service = webhooks(db, guard, secrets)
    created = await service.create(
        access(org, user),
        url="https://hooks.example.com/gorbusha",
        description="",
        events=[WebhookEvent.ORDER_CREATED],
    )
    delivery = await service.test(access(org, user), created.id)
    calls: list[httpx.Request] = []

    def refuse(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(refuse)) as client:
        parts = DeliveryParts(db.transactions, guard, secrets, client, cast("TaskSender", Tasks()))
        deliveries = WebhookDeliveries(parts, clock=lambda: NOW)
        for _ in range(4):
            await deliveries.deliver(org, delivery.id)

    settled = await _delivery(db, org, delivery.id)
    assert settled is not None
    assert (settled.status, settled.attempts, len(calls)) == ("failed", 3, 3)


class Tasks:
    def __init__(self) -> None:
        self.sent: list[object] = []

    async def send(self, task: object, payload: object) -> str:
        self.sent.append((task, payload))
        return str(uuid.uuid4())


async def _delivery(
    db: DatabaseAccess, org: uuid.UUID, delivery_id: uuid.UUID
) -> WebhookDeliveryRecord | None:
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        return await session.get(WebhookDeliveryRecord, delivery_id)


class Catalog:
    async def sku_of(self, session: object, org_id: uuid.UUID, product_id: uuid.UUID) -> str:
        del session, org_id, product_id
        return "A-1"


async def test_a_price_event_fans_out_to_a_subscribed_endpoint(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org, user = uuid.uuid4(), uuid.uuid4()
    secrets = box()
    service = webhooks(db, WebhookGuard(resolver=public), secrets)
    await service.create(
        access(org, user),
        url="https://hooks.example.com/gorbusha",
        description="",
        events=[WebhookEvent.PRICE_CHANGED],
    )
    ports = PortDirectory()
    ports.install([OPEN_CATALOG.bind(cast("OpenCatalog", Catalog()))])
    events = WebhookEvents(ports)
    received = ReceivedEvent(
        PriceChanged(
            org_id=org,
            product_id=uuid.uuid4(),
            old_purchase=None,
            old_sale=Decimal("1200"),
            new_purchase=Decimal("1000"),
            new_sale=Decimal("1300"),
        ),
        event_id=uuid.uuid4(),
        version=1,
        occurred_at=NOW,
        scope=TenancyScope(user, org),
    )
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        await events.price_changed(session, received)
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        [delivery] = list(
            await session.scalars(__import__("sqlalchemy").select(WebhookDeliveryRecord))
        )

    assert delivery.event == "catalog.price_changed"
    assert delivery.payload["sku"] == "A-1"
    assert delivery.payload["price"] == "1300"
