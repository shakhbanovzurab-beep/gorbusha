"""The analytics slice as composition sees it (G6.1: the account projection).

The projection reads orders, the catalogue and sales through their ports and writes the
derived tables. Events only mark a business day pending; the rebuild task does the work
outside the delivery's transaction.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.analytics.application.ecosystem import EcosystemDashboardReads
from gorbusha.features.analytics.application.ecosystem_projection import EcosystemProjector
from gorbusha.features.analytics.application.maintenance import AnalyticsMaintenanceService
from gorbusha.features.analytics.application.projection import AnalyticsProjector
from gorbusha.features.analytics.application.reconcile import (
    AnalyticsReconciler,
    ReconcilerParts,
)
from gorbusha.features.analytics.application.store import StoreDashboardReads
from gorbusha.features.analytics.application.supplier import SupplierDashboardReads
from gorbusha.features.analytics.channels.agent_tools import ANALYTICS_TOOLS, analytics_tools
from gorbusha.features.analytics.channels.http.ecosystem import build_ecosystem_router
from gorbusha.features.analytics.channels.http.store import build_store_router
from gorbusha.features.analytics.channels.http.supplier import build_supplier_router
from gorbusha.features.analytics.channels.subscriptions import subscriptions
from gorbusha.features.analytics.channels.tasks import (
    PERIODIC_JOBS,
    AnalyticsRebuild,
    task_handlers,
)
from gorbusha.features.analytics.contracts import ProjectionDrift
from gorbusha.features.analytics.contracts.maintenance import ANALYTICS_MAINTENANCE
from gorbusha.features.analytics.infrastructure.metrics import AnalyticsMetrics
from gorbusha.features.analytics.infrastructure.records import ANALYTICS_MODELS
from gorbusha.features.inventory.contracts.analytics import INVENTORY_ANALYTICS
from gorbusha.features.orders.contracts.analytics import ORDERS_ANALYTICS


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Build the projector from the slice ports and register the scheduled rebuilds."""
    business = services.settings.calendar.business
    projector = AnalyticsProjector(services.transactions, services.ports, business)
    ecosystem = EcosystemProjector(services.transactions, services.ports, business)
    reconciler = AnalyticsReconciler(
        services.transactions,
        services.ports,
        ReconcilerParts(projector, services.outbox, AnalyticsMetrics(services.registry)),
        business,
    )
    maintenance = AnalyticsMaintenanceService(projector, ecosystem, reconciler, business)
    yield FeatureParts(
        http_routers=(
            build_supplier_router(
                SupplierDashboardReads(services.transactions, business, services.ports),
                services.transactions,
                services.ports,
            ),
            build_store_router(
                StoreDashboardReads(services.transactions, business, services.ports),
                services.transactions,
                services.ports,
            ),
            build_ecosystem_router(
                EcosystemDashboardReads(services.transactions, business), services.ports
            ),
        ),
        subscriptions=subscriptions(business),
        task_handlers=task_handlers(
            AnalyticsRebuild(services.transactions, projector, ecosystem, reconciler, business)
        ),
        periodic_jobs=PERIODIC_JOBS,
        agent_tools=analytics_tools(services.transactions, services.ports, business),
        provides=(ANALYTICS_MAINTENANCE.bind(maintenance),),
    )


ANALYTICS: Final = FeatureModule(
    name="analytics",
    build=build,
    models=ANALYTICS_MODELS,
    events=(ProjectionDrift,),
    agent_tools=ANALYTICS_TOOLS,
    requires=(INVENTORY_ANALYTICS, ORDERS_ANALYTICS),
)
