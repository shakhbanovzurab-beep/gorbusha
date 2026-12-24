"""The sales slice as composition sees it (G3.1: tables and the sale money)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.sales.application.ingest import SalesIngest
from gorbusha.features.sales.application.manage import SalesManage
from gorbusha.features.sales.application.open_sales import OpenSaleService
from gorbusha.features.sales.application.reads import SalesReads
from gorbusha.features.sales.application.repricing import PendingSalePrices
from gorbusha.features.sales.channels.agent_specs import SALES_TOOLS
from gorbusha.features.sales.channels.agent_tools import sales_tools
from gorbusha.features.sales.channels.http.ingest import build_ingest_router
from gorbusha.features.sales.channels.http.sales import build_sales_router
from gorbusha.features.sales.contracts.analytics import SALES_ANALYTICS
from gorbusha.features.sales.contracts.events import SALES_EVENTS
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.contracts.open import OPEN_SALES
from gorbusha.features.sales.contracts.prices import PENDING_SALE_PRICES, STORE_PRICES
from gorbusha.features.sales.infrastructure.analytics_reader import SALES_ANALYTICS_READER
from gorbusha.features.sales.infrastructure.inventory_reader import STORE_SALES_READER
from gorbusha.features.sales.infrastructure.records import SALES_MODELS


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Routes and ingestion arrive in steps 2 and 3."""
    ingest = SalesIngest(services.transactions, services.outbox)
    manage = SalesManage(services.transactions, services.outbox, services.ports)
    yield FeatureParts(
        http_routers=(
            build_sales_router(
                SalesReads(services.transactions),
                ingest,
                manage,
                services.transactions,
                services.ports,
            ),
            build_ingest_router(ingest, services.transactions, services.ports),
        ),
        agent_tools=sales_tools(
            services.transactions,
            manage,
            ActionItems(services.effects, services.outbox),
        ),
        provides=(
            OPEN_SALES.bind(OpenSaleService(services.transactions, services.outbox)),
            SALES_ANALYTICS.bind(SALES_ANALYTICS_READER),
            STORE_SALES.bind(STORE_SALES_READER),
            PENDING_SALE_PRICES.bind(PendingSalePrices(services.outbox, services.ports)),
        ),
    )


SALES: Final = FeatureModule(
    name="sales",
    build=build,
    models=SALES_MODELS,
    events=SALES_EVENTS,
    agent_tools=SALES_TOOLS,
    requires=(STORE_PRICES,),
)
