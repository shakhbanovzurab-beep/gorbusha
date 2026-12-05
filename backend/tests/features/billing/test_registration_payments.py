"""The registration invoice: checkout, the signed notification and the paid activation."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import pytest
from pydantic import HttpUrl, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.application.registration_payments import (
    PaymentWiring,
    RegistrationPayments,
)
from gorbusha.features.billing.infrastructure.tbank import TbankPayment, token_of
from gorbusha.features.billing.settings import BillingSettings
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    REGISTRATION_ACCOUNTS,
    AccountBrief,
    AccountFacts,
    AccountKind,
    AccountMember,
    AccountMembership,
    AccountStatus,
    CompanyDetails,
    CreatedAccount,
)
from gorbusha.features.workspaces.domain.accounts import JobTitle
from tests.features.billing.entitlement_bench import EntitlementBench
from tests.harness.connections import fetch_rows
from tests.harness.run_slot import RunSlot

BUSINESS_PLAN_ID = UUID("0199f2a0-0000-7000-8000-000000000002")
PASSWORD = "TinkoffBankTest"
NOTIFICATION_URL = "https://datrix.tech/v1/billing/tbank/notification"
AMOUNT = 500_000


@dataclass
class FakeProvider:
    """T-Bank's Init and token check without the network."""

    password: str = PASSWORD
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def init(  # noqa: PLR0913
        self,
        order_id: str,
        amount_minor: int,
        description: str,
        *,
        notification_url: str,
        success_url: str,
        fail_url: str,
    ) -> TbankPayment:
        self.calls.append(
            {
                "order_id": order_id,
                "amount_minor": amount_minor,
                "description": description,
                "notification_url": notification_url,
                "success_url": success_url,
                "fail_url": fail_url,
            }
        )
        return TbankPayment(f"pay-{order_id}", f"https://pay.example/{order_id}")

    def signed(self, payload: dict[str, Any]) -> bool:
        token = payload.get("Token")
        return isinstance(token, str) and token_of(payload, self.password) == token


@dataclass
class FakeReader:
    """The account the person owns, with the status the test sets."""

    status: AccountStatus = AccountStatus.PENDING

    async def memberships(
        self, session: AsyncSession, user_id: UUID
    ) -> tuple[AccountMembership, ...]:
        del session
        return (
            AccountMembership(
                org_id=ACCOUNT,
                membership_id=MEMBERSHIP,
                kind=AccountKind.SUPPLIER,
                status=self.status,
                job_title=JobTitle.HEAD,
                is_owner=True,
                permissions=frozenset(),
            ),
        )

    async def accounts_of(
        self, session: AsyncSession, user_ids: Collection[UUID]
    ) -> Mapping[UUID, tuple[AccountBrief, ...]]:
        del session, user_ids
        return {}

    async def members(self, session: AsyncSession, org_id: UUID) -> tuple[AccountMember, ...]:
        del session, org_id
        return ()

    async def members_for_operator(
        self, session: AsyncSession, org_id: UUID
    ) -> tuple[AccountMember, ...]:
        del session, org_id
        return ()

    async def all_accounts(self, session: AsyncSession) -> tuple[AccountFacts, ...]:
        del session
        return ()

    async def account(self, session: AsyncSession, org_id: UUID) -> AccountFacts | None:
        del session
        if org_id != ACCOUNT:
            return None
        return AccountFacts(
            org_id=ACCOUNT,
            kind=AccountKind.SUPPLIER,
            status=self.status,
            name="Сбербанк",
            legal_name="ПАО Сбербанк",
            city="Москва",
            address="ул Вавилова, 19",
            contact_name="Греф Герман Оскарович",
            phone="",
            email="",
            since=None,
            plan_id=None,
            supplier=None,
            store=None,
        )


@dataclass
class FakeAccounts:
    """Records the activation the payment asks for."""

    activated: list[tuple[Home, UUID, UUID, UUID]] = field(default_factory=list)

    async def create(  # noqa: PLR0913, PLR0917 — the port's signature
        self,
        session: AsyncSession,
        user_id: UUID,
        account_id: UUID,
        kind: AccountKind,
        company: CompanyDetails,
        status: str = "pending",
    ) -> CreatedAccount:
        del session, user_id, account_id, kind, company, status
        raise AssertionError("the payment never creates an account")

    async def provision(
        self,
        home: Home,
        account: CreatedAccount,
        user_id: UUID,
        name: str,
        kind: AccountKind,
    ) -> None:
        del home, account, user_id, name, kind
        raise AssertionError("the payment never provisions an account")

    async def registered(self, inn: str) -> bool:
        del inn
        return False

    async def activate(self, home: Home, user_id: UUID, account_id: UUID, plan_id: UUID) -> None:
        self.activated.append((home, user_id, account_id, plan_id))


ACCOUNT = uuid4()
MEMBERSHIP = uuid4()
USER = uuid4()


class Bench:
    """The payment service with the fakes a test inspects."""

    def __init__(
        self,
        service: RegistrationPayments,
        provider: FakeProvider,
        accounts: FakeAccounts,
        reader: FakeReader,
    ) -> None:
        self.service = service
        self.provider = provider
        self.accounts = accounts
        self.reader = reader
        self.principal = Principal(USER, Home.EU, 0)


async def bench_of(entitlements: EntitlementBench) -> Bench:
    """The service over the slot's EU home, with a pending account."""
    provider = FakeProvider()
    accounts = FakeAccounts()
    reader = FakeReader()
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(reader), REGISTRATION_ACCOUNTS.bind(accounts)])
    settings = BillingSettings(
        billing_tbank_terminal_key="TinkoffBankTest",
        billing_tbank_password=SecretStr(PASSWORD),
        billing_tbank_notification_url=HttpUrl(NOTIFICATION_URL),
        billing_tbank_success_url=HttpUrl("https://datrix.tech/app/registration/success"),
        billing_tbank_fail_url=HttpUrl("https://datrix.tech/app/registration/fail"),
    )
    service = RegistrationPayments(
        PaymentWiring(
            transactions=entitlements.homes.transactions,
            ports=ports,
            outbox=entitlements.ledger_outbox,
            ledger=entitlements.ledger,
            settings=settings,
            provider=provider,
        )
    )
    return Bench(service, provider, accounts, reader)


def business_plan() -> str:
    """The seeded 5 000 ₽ monthly plan the registration sells."""
    return str(BUSINESS_PLAN_ID)


def test_the_provider_token_writes_booleans_as_json() -> None:
    assert token_of({"Success": True, "Amount": 100}, "secret") == token_of(
        {"Amount": 100, "Success": "true"}, "secret"
    )


def notification(order_id: str, amount: int = AMOUNT, status: str = "CONFIRMED") -> dict[str, Any]:
    """A notification as T-Bank signs it."""
    payload: dict[str, Any] = {
        "TerminalKey": "TinkoffBankTest",
        "OrderId": order_id,
        "Amount": amount,
        "Status": status,
        "Success": True,
        "PaymentId": 42,
    }
    payload["Token"] = token_of(payload, PASSWORD)
    return payload


async def test_checkout_creates_the_invoice_and_opens_the_provider_page(
    entitlements: EntitlementBench, run_slot: RunSlot
) -> None:
    business_plan()
    bench = await bench_of(entitlements)

    started = await bench.service.checkout(bench.principal, ACCOUNT)

    assert started.payment_url == f"https://pay.example/{started.order_id}"
    [call] = bench.provider.calls
    assert (call["amount_minor"], call["notification_url"]) == (AMOUNT, NOTIFICATION_URL)
    for name in ("success_url", "fail_url"):
        assert parse_qs(urlsplit(call[name]).query)["account_id"] == [str(ACCOUNT)]
    rows = await fetch_rows(
        run_slot.claimed.connections[Home.EU],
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

    assert bench.accounts.activated == [(Home.EU, USER, ACCOUNT, UUID(plan_id))]
    rows = await fetch_rows(
        run_slot.claimed.connections[Home.EU],
        "SELECT status, paid_at IS NOT NULL AS paid FROM payment_transactions",
    )
    assert [dict(row) for row in rows] == [{"status": "paid", "paid": True}]
    subscriptions = await fetch_rows(
        run_slot.claimed.connections[Home.EU],
        "SELECT user_id::text, plan_id::text, version FROM subscriptions",
    )
    assert [dict(row) for row in subscriptions] == [
        {"user_id": str(USER), "plan_id": plan_id, "version": 1}
    ]
    events = await fetch_rows(
        run_slot.claimed.connections[Home.EU],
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
