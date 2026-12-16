"""The orders slice as composition sees it (G2.1: tables and the state machine)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.agent_tools.bindings import AgentTool
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.catalog.contracts.market_offers import MARKET_OFFERS
from gorbusha.features.orders.application.account_data import (
    ORDERS_ACCOUNT_DATA,
    OrdersAccountData,
)
from gorbusha.features.orders.application.drafts import Drafts
from gorbusha.features.orders.application.expiry import ExpireReservations
from gorbusha.features.orders.application.intake import OrderIntakeService
from gorbusha.features.orders.application.open_orders import OpenOrderService
from gorbusha.features.orders.application.orders import OrdersView
from gorbusha.features.orders.application.realtime import OrderTopics
from gorbusha.features.orders.application.send import DraftSender
from gorbusha.features.orders.channels.agent_history import HISTORY, history_tool
from gorbusha.features.orders.channels.agent_marketplace import (
    MARKETPLACE_ORDER_TOOLS,
    marketplace_order_tools,
)
from gorbusha.features.orders.channels.agent_purchase import purchase_tools
from gorbusha.features.orders.channels.agent_purchase_specs import PURCHASE_TOOLS
from gorbusha.features.orders.channels.agent_tools import ORDERS_TOOLS, order_tools
from gorbusha.features.orders.channels.http.drafts import build_drafts_router
from gorbusha.features.orders.channels.http.orders import build_orders_router
from gorbusha.features.orders.channels.tasks import PERIODIC_JOBS, task_handlers
from gorbusha.features.orders.contracts.analytics import ORDERS_ANALYTICS
from gorbusha.features.orders.contracts.events import ORDERS_EVENTS
from gorbusha.features.orders.contracts.intake import ORDER_INTAKE
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.orders.contracts.open import OPEN_ORDERS
from gorbusha.features.orders.infrastructure.analytics_reader import (
    ORDERS_ANALYTICS_READER,
)
from gorbusha.features.orders.infrastructure.inventory_reader import (
    STORE_PURCHASES_READER,
)
from gorbusha.features.orders.infrastructure.records import ORDERS_MODELS
from gorbusha.features.workspaces.contracts.batches import (
    ACCOUNT_AVATAR_URLS,
    PUBLIC_ACCOUNTS,
)


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The slice's routes, live order stream and scheduled reservation sweep."""
    topics = OrderTopics(services.valkey)
    views = OrdersView(services.transactions, services.ports, services.outbox, topics)
    yield FeatureParts(
        http_routers=(
            build_orders_router(views, services.transactions, services.ports, topics),
            build_drafts_router(
                Drafts(services.transactions, services.ports),
                DraftSender(services.transactions, services.ports, services.outbox),
                services.transactions,
                services.ports,
            ),
        ),
        task_handlers=task_handlers(
            ExpireReservations(services.transactions, services.ports, services.outbox, topics)
        ),
        periodic_jobs=PERIODIC_JOBS,
        agent_tools=_agent_tools(services, topics),
        provides=(
            ACCOUNT_DATA_HANDLERS.bind(OrdersAccountData(services.transactions)),
            OPEN_ORDERS.bind(
                OpenOrderService(services.transactions, services.ports, services.outbox, topics)
            ),
            ORDER_INTAKE.bind(OrderIntakeService(services.transactions)),
            STORE_PURCHASES.bind(STORE_PURCHASES_READER),
            ORDERS_ANALYTICS.bind(ORDERS_ANALYTICS_READER),
        ),
    )


def _agent_tools(services: CoreServices, topics: OrderTopics) -> tuple[AgentTool, ...]:
    """Leo's `orders` toolset, the store's purchase included (ADR 0098 LO-D7), bound."""
    items = ActionItems(services.effects, services.outbox)
    parts = (services.transactions, services.ports, services.outbox, items)
    return (
        *order_tools(*parts, topics),
        *purchase_tools(*parts),
        history_tool(services.transactions, services.ports),
        *marketplace_order_tools(services.transactions),
    )


ORDERS: Final = FeatureModule(
    name="orders",
    build=build,
    models=ORDERS_MODELS,
    events=ORDERS_EVENTS,
    account_data=(ORDERS_ACCOUNT_DATA,),
    agent_tools=(*ORDERS_TOOLS, *PURCHASE_TOOLS, HISTORY, *MARKETPLACE_ORDER_TOOLS),
    requires=(MARKET_STOCK, MARKET_OFFERS, PUBLIC_ACCOUNTS, ACCOUNT_AVATAR_URLS),
)
