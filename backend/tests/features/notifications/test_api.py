"""The person's and operator's push routes over the real tables and RLS."""

import uuid

from sqlalchemy import select

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.notifications.infrastructure.records import PushDeliveryRecord
from tests.features.notifications.bench import (
    NotificationsBench,
    admin_headers,
    bearer,
    notifications_bench,
    subscription_payload,
)

__all__ = ["notifications_bench"]


async def test_settings_need_a_person_and_start_with_every_switch_on(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    person = uuid.uuid4()
    unauth = await bench.http.get("/v1/notifications/settings")
    found = await bench.http.get("/v1/notifications/settings", headers=bearer(person))

    assert unauth.status_code == 401
    assert found.status_code == 200
    body = found.json()
    assert body["push_enabled"] is True
    assert body["vapid_public_key"]
    assert body["preferences"] == {
        "messages": True,
        "calls": True,
        "orders": True,
        "support": True,
        "announcements": True,
    }
    assert body["subscriptions"] == []


async def test_register_upserts_by_endpoint_and_changes_its_owner(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    first, second = uuid.uuid4(), uuid.uuid4()
    payload = subscription_payload()
    created = await bench.http.post(
        "/v1/notifications/subscriptions", json=payload, headers=bearer(first)
    )
    again = await bench.http.post(
        "/v1/notifications/subscriptions",
        json=payload | {"device_name": "Renamed browser"},
        headers=bearer(first),
    )
    stolen = await bench.http.post(
        "/v1/notifications/subscriptions", json=payload, headers=bearer(second)
    )
    first_list = await bench.http.get("/v1/notifications/settings", headers=bearer(first))
    second_list = await bench.http.get("/v1/notifications/settings", headers=bearer(second))

    assert created.status_code == 201
    assert again.json()["id"] == created.json()["id"]
    assert again.json()["device_name"] == "Renamed browser"
    assert stolen.status_code == 201
    assert stolen.json()["id"] != created.json()["id"]
    assert first_list.json()["subscriptions"] == []
    assert [item["id"] for item in second_list.json()["subscriptions"]] == [stolen.json()["id"]]


async def test_removing_a_foreign_subscription_answers_not_found(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    owner, stranger = uuid.uuid4(), uuid.uuid4()
    created = (
        await bench.http.post(
            "/v1/notifications/subscriptions",
            json=subscription_payload(),
            headers=bearer(owner),
        )
    ).json()
    refused = await bench.http.delete(
        f"/v1/notifications/subscriptions/{created['id']}", headers=bearer(stranger)
    )
    removed = await bench.http.delete(
        f"/v1/notifications/subscriptions/{created['id']}", headers=bearer(owner)
    )

    assert refused.status_code == 404
    assert refused.json()["error"]["code"] == "push_subscription_not_found"
    assert removed.status_code == 204


async def test_invalid_values_are_refused_with_stable_codes(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    person = uuid.uuid4()
    bad_endpoint = await bench.http.post(
        "/v1/notifications/subscriptions",
        json=subscription_payload("https://example.com/push"),
        headers=bearer(person),
    )
    unknown = await bench.http.patch(
        "/v1/notifications/settings", json={"sms": True}, headers=bearer(person)
    )
    saved = await bench.http.patch(
        "/v1/notifications/settings", json={"orders": False}, headers=bearer(person)
    )

    assert (bad_endpoint.status_code, bad_endpoint.json()["error"]["code"]) == (
        422,
        "push_endpoint_invalid",
    )
    assert (unknown.status_code, unknown.json()["error"]["code"]) == (422, "validation_error")
    assert saved.status_code == 200
    assert saved.json()["orders"] is False
    assert saved.json()["support"] is True


async def test_test_push_respects_preferences_and_localizes_its_text(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    person = uuid.uuid4()
    bench.profiles.languages[person] = "ru"
    await bench.http.post(
        "/v1/notifications/subscriptions",
        json=subscription_payload(),
        headers=bearer(person),
    )
    await bench.http.patch(
        "/v1/notifications/settings", json={"announcements": False}, headers=bearer(person)
    )
    suppressed = await bench.http.post("/v1/notifications/test", headers=bearer(person))
    await bench.http.patch(
        "/v1/notifications/settings", json={"announcements": True}, headers=bearer(person)
    )
    queued = await bench.http.post("/v1/notifications/test", headers=bearer(person))

    assert suppressed.json() == {"queued": 0}
    assert queued.json() == {"queued": 1}
    async with bench.transactions.begin(TenancyScope(person), read_only=True) as session:
        row = await session.scalar(select(PushDeliveryRecord))
    assert row is not None
    assert row.category == "announcements"
    assert row.body == "Push-уведомления настроены на этом устройстве."


async def test_unsubscribe_is_owned_and_idempotent(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    person, other = uuid.uuid4(), uuid.uuid4()
    payload = subscription_payload()
    await bench.http.post("/v1/notifications/subscriptions", json=payload, headers=bearer(person))
    stranger = await bench.http.post(
        "/v1/notifications/unsubscribe",
        json={"endpoint": payload["endpoint"]},
        headers=bearer(other),
    )
    removed = await bench.http.post(
        "/v1/notifications/unsubscribe",
        json={"endpoint": payload["endpoint"]},
        headers=bearer(person),
    )
    repeated = await bench.http.post(
        "/v1/notifications/unsubscribe",
        json={"endpoint": payload["endpoint"]},
        headers=bearer(person),
    )
    settings = await bench.http.get("/v1/notifications/settings", headers=bearer(person))

    assert (stranger.status_code, removed.status_code, repeated.status_code) == (204, 204, 204)
    assert settings.json()["subscriptions"] == []


async def test_admin_broadcast_dedupes_and_skips_people_who_opted_out(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    first, second = uuid.uuid4(), uuid.uuid4()
    for person in (first, second):
        await bench.http.post(
            "/v1/notifications/subscriptions",
            json=subscription_payload(),
            headers=bearer(person),
        )
    await bench.http.patch(
        "/v1/notifications/settings", json={"announcements": False}, headers=bearer(second)
    )
    body = {
        "title": "Maintenance",
        "body": "Tonight at 02:00.",
        "url": "/app/dashboard",
        "dedupe_key": "maintenance-2026-12-20",
    }
    unauthorized = await bench.http.post("/v1/admin/notifications/broadcast", json=body)
    sent = await bench.http.post(
        "/v1/admin/notifications/broadcast", json=body, headers=admin_headers()
    )
    repeated = await bench.http.post(
        "/v1/admin/notifications/broadcast", json=body, headers=admin_headers()
    )

    assert unauthorized.status_code == 401
    assert sent.json() == {"queued": 1}
    assert repeated.json() == {"queued": 0}
    async with bench.transactions.begin(TenancyScope(first), read_only=True) as session:
        assert await session.scalar(select(PushDeliveryRecord)) is not None
    async with bench.transactions.begin(TenancyScope(second), read_only=True) as session:
        assert await session.scalar(select(PushDeliveryRecord)) is None


async def test_admin_personal_push_and_rate_limit_of_the_test_button(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    person = uuid.uuid4()
    await bench.http.post(
        "/v1/notifications/subscriptions",
        json=subscription_payload(),
        headers=bearer(person),
    )
    personal = await bench.http.post(
        f"/v1/admin/notifications/users/{person}",
        json={
            "title": "Hello",
            "body": "Personal message",
            "url": "/app/orders",
            "category": "orders",
        },
        headers=admin_headers(),
    )
    statuses = [
        (await bench.http.post("/v1/notifications/test", headers=bearer(person))).status_code
        for _ in range(6)
    ]

    assert personal.json() == {"queued": 1}
    assert statuses == [200, 200, 200, 200, 200, 429]
