"""Billing's part of a person's export, transfer and erasure (ADR 0045 point 7)."""

from datetime import timedelta
from uuid import UUID, uuid4

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.features.billing.application.account_data import BillingAccountData
from tests.features.billing.catalogue_bench import created, plan_draft
from tests.features.billing.entitlement_bench import EntitlementBench


async def test_export_and_erasure_cover_the_subscription_and_its_queue(
    entitlements: EntitlementBench,
) -> None:
    pro = await created(entitlements.catalogue, "/v1/admin/plans", plan_draft("pro"))
    start = await created(entitlements.catalogue, "/v1/admin/plans", plan_draft("start"))
    user_id = uuid4()
    await entitlements.subscribe(user_id, (pro, "pro"), timedelta(days=5), ((UUID(start), 7),))
    handler = BillingAccountData(entitlements.db.transactions)
    russian = AccountRef(user_id)

    exported = {
        item.name: b"".join([chunk async for chunk in item.chunks])
        async for item in handler.export(russian)
    }
    await handler.erase(russian)

    assert set(exported) == {
        "subscriptions.jsonl", "subscription_segments.jsonl", "usage_events.jsonl",
        "free_plan_devices.jsonl", "token_usage.jsonl", "premium_credit_ledger.jsonl",
        "sales_inquiries.jsonl", "payment_transactions.jsonl",
    }  # fmt: skip
    assert pro.encode() in exported["subscriptions.jsonl"]
    assert b'"remaining_days": 7' in exported["subscription_segments.jsonl"]
    assert await handler.remains(russian) == ()
