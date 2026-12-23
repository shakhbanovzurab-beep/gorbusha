"""The catalog slice as composition sees it (G1.2: imports and price-list reads)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Final

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.agent_tools.bindings import AgentTool
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.ports.keys import PortBinding
from gorbusha.features.catalog.application.account_data import (
    CATALOG_ACCOUNT_DATA,
    CatalogAccountData,
)
from gorbusha.features.catalog.application.automation import Automation
from gorbusha.features.catalog.application.bulk_snapshot import CatalogSnapshots
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.exports import CatalogExports
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.job_recovery import CatalogJobRecovery
from gorbusha.features.catalog.application.market_offer_search import MarketOfferSearch
from gorbusha.features.catalog.application.market_reads import MarketReads
from gorbusha.features.catalog.application.market_stock import MarketStockService
from gorbusha.features.catalog.application.market_supply import MarketSupplyReader
from gorbusha.features.catalog.application.markup import Markup
from gorbusha.features.catalog.application.markup_rules import MarkupRules
from gorbusha.features.catalog.application.open_catalog import OpenCatalogService
from gorbusha.features.catalog.application.price_intake.build import PriceIntake
from gorbusha.features.catalog.application.price_lists import PriceLists
from gorbusha.features.catalog.application.price_reading import PriceListReading, rouble_rate
from gorbusha.features.catalog.application.product_edits import ProductEdits
from gorbusha.features.catalog.application.recompute import RecomputeListings
from gorbusha.features.catalog.application.sql_query import SqlRunner, StoreSqlRunner
from gorbusha.features.catalog.application.vendors import Vendors
from gorbusha.features.catalog.application.views import SavedViews
from gorbusha.features.catalog.channels.agent_compare import COMPARE, compare_tool
from gorbusha.features.catalog.channels.agent_edit import EDIT, edit_tool
from gorbusha.features.catalog.channels.agent_market_admin import (
    MARKET_OFFERS_SPEC,
    market_admin_tools,
)
from gorbusha.features.catalog.channels.agent_rows import rows_tool
from gorbusha.features.catalog.channels.agent_tools import CATALOG_TOOLS, catalog_tools
from gorbusha.features.catalog.channels.http.automation import build_automation_router
from gorbusha.features.catalog.channels.http.bulk import HttpBulkSerializer, build_bulk_router
from gorbusha.features.catalog.channels.http.catalog import CatalogWrites, build_catalog_router
from gorbusha.features.catalog.channels.http.exports import build_exports_router
from gorbusha.features.catalog.channels.http.market import build_market_router
from gorbusha.features.catalog.channels.http.markup import build_markup_router
from gorbusha.features.catalog.channels.http.pdf_export import build_catalog_pdf_router
from gorbusha.features.catalog.channels.http.query import (
    build_query_router,
    build_store_query_router,
)
from gorbusha.features.catalog.channels.http.views import build_views_router
from gorbusha.features.catalog.channels.subscriptions import subscriptions
from gorbusha.features.catalog.channels.tasks import PERIODIC_JOBS, task_handlers
from gorbusha.features.catalog.contracts.analytics import CATALOG_ANALYTICS
from gorbusha.features.catalog.contracts.events import CATALOG_EVENTS
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.catalog.contracts.market_offers import MARKET_OFFERS
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.catalog.contracts.price_lists import PRICE_LIST_READER
from gorbusha.features.catalog.contracts.supply import MARKET_SUPPLY
from gorbusha.features.catalog.infrastructure.analytics_reader import CATALOG_ANALYTICS_READER
from gorbusha.features.catalog.infrastructure.models import CATALOG_MODELS
from gorbusha.features.catalog.infrastructure.snapshot_metrics import SnapshotMetrics
from gorbusha.features.files.contracts import UPLOADS
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATAR_URLS


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Build the import service, the price-list routes and the parse task."""
    reader = PriceListReading(
        PriceIntake(services.ai, services.cache, services.ports),
        lambda currency: rouble_rate(services.exchange_rates, currency),
    )
    importer = PriceListImporter(services.transactions, services.objects, services.outbox, reader)
    reads = CatalogReads(services.transactions)
    exports = CatalogExports(services.transactions, services.objects, services.tasks)
    automation = Automation(services.transactions, services.tasks)
    markup = Markup(services.transactions, services.outbox)
    snapshots = CatalogSnapshots(
        services.transactions,
        services.cache,
        services.locks,
        HttpBulkSerializer(),
        SnapshotMetrics(services.registry),
    )
    yield FeatureParts(
        http_routers=(
            build_bulk_router(snapshots, services.transactions, services.ports),
            build_markup_router(
                markup,
                reads,
                services.transactions,
                services.ports,
            ),
            build_market_router(
                MarketReads(services.transactions, services.ports, services.cache),
                services.transactions,
                services.ports,
            ),
            build_query_router(
                SqlRunner(services.transactions, outbox=services.outbox),
                services.transactions,
                services.ports,
            ),
            build_store_query_router(
                StoreSqlRunner(services.transactions), services.transactions, services.ports
            ),
            build_views_router(
                SavedViews(services.transactions), services.transactions, services.ports
            ),
            build_exports_router(exports, services.transactions, services.ports),
            build_catalog_pdf_router(services.transactions, services.ports),
            build_automation_router(automation, services.transactions, services.ports),
            build_catalog_router(
                reads,
                CatalogWrites(
                    Vendors(services.transactions, services.outbox),
                    PriceLists(
                        services.transactions, services.ports, services.tasks, services.outbox
                    ),
                    ProductEdits(services.transactions, services.outbox),
                ),
                services.transactions,
                services.ports,
            ),
        ),
        task_handlers=task_handlers(
            importer,
            RecomputeListings(services.transactions, services.outbox),
            exports,
            snapshots,
            CatalogJobRecovery(services.transactions, (importer, exports), services.tasks),
        ),
        periodic_jobs=PERIODIC_JOBS,
        subscriptions=subscriptions(services.tasks),
        agent_tools=_agent_tools(services),
        provides=_provided(services, reader),
    )


def _provided(services: CoreServices, reader: PriceListReading) -> tuple[PortBinding[Any], ...]:
    """The ports other slices reach the catalogue through."""
    return (
        ACCOUNT_DATA_HANDLERS.bind(CatalogAccountData(services.transactions, services.objects)),
        MARKET_STOCK.bind(MarketStockService(services.transactions, services.ports)),
        MARKET_OFFERS.bind(MarketOfferSearch(services.transactions)),
        MARKET_SUPPLY.bind(MarketSupplyReader()),
        OPEN_CATALOG.bind(OpenCatalogService(services.transactions, services.outbox)),
        CATALOG_ANALYTICS.bind(CATALOG_ANALYTICS_READER),
        PRICE_LIST_READER.bind(reader),
    )


def _agent_tools(services: CoreServices) -> tuple[AgentTool, ...]:
    """Leo's `catalog` and `catalog_sql` toolsets, bound (ADR 0098 LO-D4, LO-D7)."""
    items = ActionItems(services.effects, services.outbox)
    return (
        *catalog_tools(services.transactions, services.ports, MarkupRules(services.outbox), items),
        rows_tool(services.transactions, services.ports, (items, services.outbox)),
        compare_tool(services.transactions, services.ports),
        edit_tool(
            services.transactions,
            services.ports,
            (ProductEdits(services.transactions, services.outbox), items),
        ),
        *market_admin_tools(MarketOfferSearch(services.transactions)),
    )


CATALOG: Final = FeatureModule(
    name="catalog",
    build=build,
    models=CATALOG_MODELS,
    events=CATALOG_EVENTS,
    account_data=(CATALOG_ACCOUNT_DATA,),
    agent_tools=(*CATALOG_TOOLS, COMPARE, EDIT, MARKET_OFFERS_SPEC),
    requires=(UPLOADS, ACCOUNT_AVATAR_URLS),
)
