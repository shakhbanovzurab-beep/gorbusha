"""A redelivered registration payment is applied once, even after a partial crash."""

from uuid import UUID

import pytest

from tests.features.billing.entitlement_bench import EntitlementBench
from tests.features.billing.test_registration_payments import (
    ACCOUNT,
    USER,
    bench_of,
    business_plan,
    notification,
)
from tests.harness.connections import fetch_rows
from tests.harness.run_slot import RunSlot


async def test_a_retry_after_the_apply_crash_extends_the_subscription_only_once(
    entitlements: EntitlementBench, run_slot: RunSlot, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan_id = business_plan()
    bench = await bench_of(entitlements)
    started = await bench.service.checkout(bench.principal, ACCOUNT)
    original = bench.service._mark_paid

    async def fail_mark(_: UUID) -> None:
        raise RuntimeError("crash before the invoice was marked paid")

    monkeypatch.setattr(bench.service, "_mark_paid", fail_mark)
    with pytest.raises(RuntimeError):
        await bench.service.notified(notification(started.order_id))
    monkeypatch.setattr(bench.service, "_mark_paid", original)
    await bench.service.notified(notification(started.order_id))

    subscriptions = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT user_id::text, plan_id::text, version FROM subscriptions",
    )
    assert [dict(row) for row in subscriptions] == [
        {"user_id": str(USER), "plan_id": plan_id, "version": 1}
    ]
    events = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT event_type FROM outbox_messages ORDER BY event_type",
    )
    assert [row["event_type"] for row in events] == [
        "billing.payment.succeeded",
        "billing.subscription.changed",
    ]
