"""The registration invoice: checkout, the signed notification and the paid activation."""

from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.billing.infrastructure.tbank import token_of
from gorbusha.features.workspaces.contracts import AccountStatus
from tests.features.billing.entitlement_bench import EntitlementBench
from tests.features.billing.registration_bench import (
    ACCOUNT,
    AMOUNT,
    NOTIFICATION_URL,
    USER,
    bench_of,
    business_plan,
    notification,
)
from tests.harness.connections import fetch_rows
from tests.harness.run_slot import RunSlot


def test_the_provider_token_writes_booleans_as_json() -> None:
    assert token_of({"Success": True, "Amount": 100}, "secret") == token_of(
        {"Amount": 100, "Success": "true"}, "secret"
    )


async def test_checkout_creates_the_invoice_and_opens_the_provider_page(
    entitlements: EntitlementBench, run_slot: RunSlot
) -> None:
    business_plan()
    bench = await bench_of(entitlements)

    started = await bench.service.checkout(bench.principal, ACCOUNT)

    assert started.payment_url == f"https://pay.example/{started.order_id}"
    [call] = bench.provider.calls
    assert (call.amount_minor, call.notification_url) == (AMOUNT, NOTIFICATION_URL)
    for url in (call.success_url, call.fail_url):
        assert parse_qs(urlsplit(url).query)["account_id"] == [str(ACCOUNT)]
    rows = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT status, amount_minor, currency, payment_url FROM payment_transactions",
    )
    assert [dict(row) for row in rows] == [
        {
            "status": "pending",
            "amount_minor": AMOUNT,
            "currency": "RUB",
            "payment_url": started.payment_url,
        }
    ]


async def test_a_signed_notification_pays_the_account_once(
    entitlements: EntitlementBench, run_slot: RunSlot
) -> None:
    plan_id = business_plan()
    bench = await bench_of(entitlements)
    started = await bench.service.checkout(bench.principal, ACCOUNT)

    await bench.service.notified(notification(started.order_id))
    await bench.service.notified(notification(started.order_id))

    assert bench.accounts.activated == [(USER, ACCOUNT, UUID(plan_id))]
    rows = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT status, paid_at IS NOT NULL AS paid FROM payment_transactions",
    )
    assert [dict(row) for row in rows] == [{"status": "paid", "paid": True}]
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


async def test_a_forged_or_wrong_amount_notification_changes_nothing(
    entitlements: EntitlementBench,
) -> None:
    business_plan()
    bench = await bench_of(entitlements)
    started = await bench.service.checkout(bench.principal, ACCOUNT)

    forged = notification(started.order_id)
    forged["Token"] = "0" * 64
    with pytest.raises(AppError) as refused:
        await bench.service.notified(forged)
    assert (refused.value.code, refused.value.status.value) == (
        "payment_notification_invalid",
        403,
    )

    wrong = notification(started.order_id, amount=AMOUNT + 1)
    with pytest.raises(AppError) as mismatched:
        await bench.service.notified(wrong)
    assert (mismatched.value.code, mismatched.value.status.value) == (
        "payment_amount_mismatch",
        409,
    )
    assert bench.accounts.activated == []


async def test_a_paid_account_has_nothing_pending(entitlements: EntitlementBench) -> None:
    business_plan()
    bench = await bench_of(entitlements)
    bench.reader.status = AccountStatus.ACTIVE

    with pytest.raises(AppError) as refused:
        await bench.service.pending(bench.principal)

    assert refused.value.code == "payment_not_found"


async def test_an_active_account_is_not_invoiced_again(entitlements: EntitlementBench) -> None:
    business_plan()
    bench = await bench_of(entitlements)
    bench.reader.status = AccountStatus.ACTIVE

    with pytest.raises(AppError) as refused:
        await bench.service.checkout(bench.principal, ACCOUNT)

    assert (refused.value.code, refused.value.status.value) == ("account_already_active", 409)
    assert bench.provider.calls == []


async def test_an_unpaid_account_sees_its_pending_invoice(entitlements: EntitlementBench) -> None:
    business_plan()
    bench = await bench_of(entitlements)
    started = await bench.service.checkout(bench.principal, ACCOUNT)

    waiting = await bench.service.pending(bench.principal)
    state = await bench.service.status(bench.principal, ACCOUNT)
    assert (waiting.account_id, waiting.kind, waiting.status) == (
        ACCOUNT,
        "supplier",
        "pending",
    )
    assert waiting.payment_url == started.payment_url

    assert (state.status, state.payment_url, state.amount_minor, state.currency) == (
        "pending",
        started.payment_url,
        AMOUNT,
        "RUB",
    )
