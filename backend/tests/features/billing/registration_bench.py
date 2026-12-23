"""The registration payment over its fakes: the provider, the account and its activation."""

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from pydantic import HttpUrl, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.access.accounts import JobTitle
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.application.registration_payment_apply import PaymentWiring
from gorbusha.features.billing.application.registration_payments import RegistrationPayments
from gorbusha.features.billing.infrastructure.tbank import Invoice, TbankPayment, token_of
from gorbusha.features.billing.settings import BillingSettings
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    REGISTRATION_ACCOUNTS,
    AccountFacts,
    AccountKind,
    AccountMember,
    AccountMembership,
    AccountStatus,
)
from tests.features.billing.entitlement_bench import EntitlementBench

BUSINESS_PLAN_ID = UUID("0199f2a0-0000-7000-8000-000000000002")
PASSWORD = "TinkoffBankTest"
NOTIFICATION_URL = "https://datrix.tech/v1/billing/tbank/notification"
AMOUNT = 500_000


@dataclass
class FakeProvider:
    """T-Bank's Init and token check without the network."""

    password: str = PASSWORD
    calls: list[Invoice] = field(default_factory=list)

    async def init(self, invoice: Invoice) -> TbankPayment:
        self.calls.append(invoice)
        return TbankPayment(f"pay-{invoice.order_id}", f"https://pay.example/{invoice.order_id}")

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

    activated: list[tuple[UUID, UUID, UUID]] = field(default_factory=list)

    async def activate(self, user_id: UUID, account_id: UUID, plan_id: UUID) -> None:
        self.activated.append((user_id, account_id, plan_id))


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
        self.principal = Principal(USER, 0)


async def bench_of(entitlements: EntitlementBench) -> Bench:
    """The service over the slot's database, with a pending account."""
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
            transactions=entitlements.db.transactions,
            ports=ports,
            outbox=entitlements.ledger_outbox,
            ledger=entitlements.ledger,
            effects=entitlements.effects,
            settings=settings,
            provider=provider,
        )
    )
    return Bench(service, provider, accounts, reader)


def business_plan() -> str:
    """The seeded 5 000 ₽ monthly plan the registration sells."""
    return str(BUSINESS_PLAN_ID)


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
