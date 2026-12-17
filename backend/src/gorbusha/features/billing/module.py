"""The billing slice as composition sees it (billing plan §3.1).

Step 2 added the catalogue in the database with the admin's plan and promo code routes;
step 3 subscriptions, the cached `Entitlements` and billing's part of the native
`/v1/auth/me`. Step 4 adds the month's minutes with their allowance, and step 5 the weekly
tokens, the packs ledger and its settlement of cost rows, and step 6 the person's plans,
usage and sales inquiries; step 7 Leo's plan and usage tools and the inv-4 monitor.
Payments join in later steps.
"""

import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.billing.application.account_data import ACCOUNT_DATA, BillingAccountData
from gorbusha.features.billing.application.account_seats import AccountSeats
from gorbusha.features.billing.application.catalogue import Catalogue
from gorbusha.features.billing.application.commerce_facts import CommerceFactsReader
from gorbusha.features.billing.application.entitlement_snapshots import EntitlementSnapshots
from gorbusha.features.billing.application.minutes import MinutesMeter
from gorbusha.features.billing.application.native_me import BillingMe
from gorbusha.features.billing.application.people_views import PeopleViews
from gorbusha.features.billing.application.promo_codes import PromoCodes
from gorbusha.features.billing.application.registration_payments import (
    PaymentWiring,
    RegistrationPayments,
)
from gorbusha.features.billing.application.sales import SalesInquiries
from gorbusha.features.billing.application.subscription_ledger import SubscriptionLedger
from gorbusha.features.billing.application.tokens import TokenSettlement, TokenStanding
from gorbusha.features.billing.channels.agent_promos import PROMO_TOOLS, promo_tools
from gorbusha.features.billing.channels.agent_tools import BILLING_TOOLS, billing_tools
from gorbusha.features.billing.channels.http.admin_plans import build_admin_plans_router
from gorbusha.features.billing.channels.http.admin_promo_codes import (
    build_admin_promo_codes_router,
)
from gorbusha.features.billing.channels.http.plans import build_plans_router
from gorbusha.features.billing.channels.http.usage import build_usage_router
from gorbusha.features.billing.contracts import (
    COMMERCE_FACTS,
    ENTITLEMENTS,
    MINUTES_ALLOWANCE,
    TOKEN_ALLOWANCE,
    USAGE_TOMBSTONES,
)
from gorbusha.features.billing.contracts.events import (
    PaymentRefunded,
    PaymentSucceeded,
    QuotaExhausted,
    SalesInquiryReceived,
    SeatsChanged,
    SubscriptionChanged,
)
from gorbusha.features.billing.infrastructure.entitlement_cache import EntitlementCache
from gorbusha.features.billing.infrastructure.minutes_records import (
    FreePlanDeviceRecord,
    UsageEventRecord,
)
from gorbusha.features.billing.infrastructure.payment_metrics import PaymentMetrics
from gorbusha.features.billing.infrastructure.payment_records import PaymentRecord
from gorbusha.features.billing.infrastructure.plan_holders import SubscriptionHolders
from gorbusha.features.billing.infrastructure.plan_records import TariffRecord
from gorbusha.features.billing.infrastructure.promo_records import (
    PaymentRouteRecord,
    PromoCodeRecord,
)
from gorbusha.features.billing.infrastructure.sales_records import SalesInquiryRecord
from gorbusha.features.billing.infrastructure.subscription_records import (
    SubscriptionRecord,
    SubscriptionSegmentRecord,
)
from gorbusha.features.billing.infrastructure.tbank import TbankClient
from gorbusha.features.billing.infrastructure.token_records import (
    CreditLedgerRecord,
    TokenUsageRecord,
)
from gorbusha.features.billing.objectives import BILLING_MONITORS
from gorbusha.features.billing.settings import BillingSettings, billing_payments_configured
from gorbusha.features.identity.contracts import ME_CONTRIBUTIONS
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, SEAT_ALLOWANCE


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The admin's catalogue routes and the entitlement ports."""
    business = services.settings.calendar.business
    cache = EntitlementCache(services.valkey)
    snapshots = EntitlementSnapshots(services.transactions, cache, ports=services.ports)
    meter = MinutesMeter(services.transactions, (snapshots, services.ports), business=business)
    views = PeopleViews(
        services.transactions, (snapshots, meter, services.ports), business=business
    )
    inquiries = SalesInquiries(services.transactions, services.outbox)
    standing = TokenStanding(services.transactions, snapshots, business=business)
    # Счётчик inv-4 виден с нуля во всех ролях; растить его будет сверка платежей (шаг 8).
    PaymentMetrics(services.registry)
    catalogue = Catalogue(
        services.transactions, (SubscriptionHolders(services.transactions), cache)
    )
    codes = PromoCodes(services.transactions, business=business)
    settings = services.settings.features.get(BillingSettings)
    ledger = SubscriptionLedger(services.outbox, cache)
    async with _tbank_client(settings) as provider:
        _payments = RegistrationPayments(
            PaymentWiring(
                transactions=services.transactions,
                ports=services.ports,
                outbox=services.outbox,
                ledger=ledger,
                effects=services.effects,
                settings=settings,
                provider=provider,
            )
        )
        yield FeatureParts(
            http_routers=(
                build_admin_plans_router(catalogue, services.ports),
                build_admin_promo_codes_router(codes, services.ports),
                build_plans_router(views, inquiries, services.ports, services.rate_limiter),
                build_usage_router(views, services.ports),
            ),
            provides=(
                SEAT_ALLOWANCE.bind(AccountSeats()),
                ENTITLEMENTS.bind(snapshots),
                ME_CONTRIBUTIONS.bind(BillingMe(snapshots, meter, business=business)),
                MINUTES_ALLOWANCE.bind(meter),
                USAGE_TOMBSTONES.bind(meter),
                TOKEN_ALLOWANCE.bind(standing),
                COMMERCE_FACTS.bind(CommerceFactsReader(catalogue, codes)),
                ACCOUNT_DATA_HANDLERS.bind(BillingAccountData(services.transactions)),
            ),
            cost_settlements=(TokenSettlement(snapshots, business),),
            agent_tools=(
                *billing_tools(views, standing),
                *promo_tools(
                    codes, (services.transactions, ActionItems(services.effects, services.outbox))
                ),
            ),
        )


@asynccontextmanager
async def _tbank_client(settings: BillingSettings) -> AsyncIterator[TbankClient | None]:
    """Open the acquirer client when the terminal is configured; close it with the process."""
    if settings.billing_tbank_terminal_key is None or settings.billing_tbank_password is None:
        yield None
        return
    # T-Bank подписан Russian Trusted Sub CA: берём системное хранилище образа, а не certifi.
    context = ssl.create_default_context()
    async with httpx.AsyncClient(verify=context) as http:
        yield TbankClient(
            http,
            settings.billing_tbank_terminal_key,
            settings.billing_tbank_password.get_secret_value(),
            str(settings.billing_tbank_api_url),
        )


BILLING = FeatureModule(
    name="billing",
    build=build,
    requires=(ACCOUNT_READER,),
    production_checks=(billing_payments_configured,),
    settings=(BillingSettings,),
    account_data=(ACCOUNT_DATA,),
    monitors=BILLING_MONITORS,
    agent_tools=(*BILLING_TOOLS, *PROMO_TOOLS),
    models=(
        TariffRecord,
        PromoCodeRecord,
        PaymentRouteRecord,
        SubscriptionRecord,
        SubscriptionSegmentRecord,
        UsageEventRecord,
        FreePlanDeviceRecord,
        TokenUsageRecord,
        CreditLedgerRecord,
        SalesInquiryRecord,
        PaymentRecord,
    ),
    events=(
        PaymentSucceeded,
        PaymentRefunded,
        SubscriptionChanged,
        SeatsChanged,
        QuotaExhausted,
        SalesInquiryReceived,
    ),
)
