"""A person's notification data: export leaves secrets out and erasure removes everything."""

import json
import uuid
from collections.abc import AsyncIterator

from sqlalchemy import select

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.notifications.application.account_data import NotificationsAccountData
from gorbusha.features.notifications.infrastructure.records import (
    NotificationPreferenceRecord,
    PushDeliveryRecord,
    PushSubscriptionRecord,
)
from tests.features.notifications.bench import (
    NotificationsBench,
    bearer,
    notifications_bench,
    subscription_payload,
)

__all__ = ["notifications_bench"]


async def _lines(stream: AsyncIterator[bytes]) -> list[dict[str, object]]:
    chunks = [chunk async for chunk in stream]
    return [json.loads(line) for line in b"".join(chunks).decode().splitlines() if line]


async def test_export_omits_sealed_credentials_and_erasure_deletes_rows(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    person = uuid.uuid4()
    payload = subscription_payload()
    await bench.http.post("/v1/notifications/subscriptions", json=payload, headers=bearer(person))
    await bench.http.patch(
        "/v1/notifications/settings", json={"orders": False}, headers=bearer(person)
    )
    await bench.http.post("/v1/notifications/test", headers=bearer(person))
    handler = NotificationsAccountData(bench.transactions)
    account = AccountRef(person)

    files = {file.name: await _lines(file.chunks) async for file in handler.export(account)}
    assert files["push_subscriptions.jsonl"][0]["endpoint_host"] == "fcm.googleapis.com"
    assert "secret_sealed" not in files["push_subscriptions.jsonl"][0]
    assert payload["endpoint"] not in json.dumps(files)
    assert payload["keys"]["auth"] not in json.dumps(files)
    assert files["notification_preferences.jsonl"][0]["orders"] is False
    assert files["push_deliveries.jsonl"][0]["category"] == "announcements"

    await handler.erase(account)
    async with bench.transactions.begin(TenancyScope(person), read_only=True) as session:
        assert list(await session.scalars(select(NotificationPreferenceRecord))) == []
        assert list(await session.scalars(select(PushSubscriptionRecord))) == []
        assert list(await session.scalars(select(PushDeliveryRecord))) == []
    assert await handler.remains(account) == ()
