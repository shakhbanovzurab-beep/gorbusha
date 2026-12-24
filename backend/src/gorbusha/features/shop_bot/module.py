"""The Telegram showcase slice as composition sees it."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.inventory.contracts.assortment import STORE_ASSORTMENT
from gorbusha.features.sales.contracts.open import OPEN_SALES
from gorbusha.features.sales.contracts.origin import SALE_ORIGINS
from gorbusha.features.sales.contracts.prices import STORE_PRICES
from gorbusha.features.shop_bot.application.assistant import ShopAssistant
from gorbusha.features.shop_bot.application.buyer_notices import BuyerNotices
from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.context import ShopParts
from gorbusha.features.shop_bot.application.customers import ShopCustomers
from gorbusha.features.shop_bot.application.families import FamilyClassifier
from gorbusha.features.shop_bot.application.favorites import Favorites
from gorbusha.features.shop_bot.application.handler import ShopHandler
from gorbusha.features.shop_bot.application.order_origin import RequestOrigin
from gorbusha.features.shop_bot.application.orders import ShopOrders
from gorbusha.features.shop_bot.application.sessions import ShopSessions
from gorbusha.features.shop_bot.application.settings import ShopSettingsService
from gorbusha.features.shop_bot.channels.http.orders import build_orders_router
from gorbusha.features.shop_bot.channels.http.settings import build_settings_router
from gorbusha.features.shop_bot.channels.subscriptions import subscriptions
from gorbusha.features.shop_bot.channels.tasks import task_handlers
from gorbusha.features.shop_bot.contracts.bot import BOT_SENDER, SHOP_BOT
from gorbusha.features.shop_bot.contracts.events import SHOP_BOT_EVENTS
from gorbusha.features.shop_bot.infrastructure.records import SHOP_BOT_MODELS
from gorbusha.features.shop_bot.settings import ShopBotSettings
from gorbusha.features.workspaces.contracts import PUBLIC_ACCOUNT_READER


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The showcase over the connected bot, the catalogue and the basket store."""
    settings = ShopSettingsService(services.transactions, services.ports)
    showcase = services.settings.features.get(ShopBotSettings)
    classifier = FamilyClassifier(services.ai, showcase.route())
    customers = ShopCustomers(services.transactions)
    carts = Carts(services.transactions)
    favorites = Favorites(services.transactions)
    orders = ShopOrders(services.transactions, services.outbox, ports=services.ports)
    sessions = ShopSessions(services.transactions)
    handler = ShopHandler(
        ShopParts(
            services.transactions,
            services.ports,
            settings,
            ShopCatalog(services.ports, classifier),
            customers,
            carts,
            orders,
            sessions,
            favorites,
            ShopAssistant(services.ai, showcase.route()),
            services.rate_limiter,
            showcase.shop_bot_ai_daily_requests,
        )
    )
    yield FeatureParts(
        http_routers=(
            build_settings_router(settings, services.transactions, services.ports),
            build_orders_router(orders, services.transactions, services.ports),
        ),
        provides=(
            SHOP_BOT.bind(handler),
            SALE_ORIGINS.bind(RequestOrigin(services.outbox)),
        ),
        subscriptions=subscriptions(services.tasks),
        task_handlers=task_handlers(BuyerNotices(orders, services.ports)),
    )


SHOP_BOT_FEATURE: Final = FeatureModule(
    name="shop_bot",
    build=build,
    models=SHOP_BOT_MODELS,
    events=SHOP_BOT_EVENTS,
    settings=(ShopBotSettings,),
    requires=(
        OPEN_CATALOG,
        STORE_ASSORTMENT,
        STORE_PRICES,
        BOT_SENDER,
        PUBLIC_ACCOUNT_READER,
        OPEN_SALES,
    ),
)
