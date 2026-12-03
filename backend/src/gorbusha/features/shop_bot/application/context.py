"""The context and collaborators of one showcase update."""

from dataclasses import dataclass
from uuid import UUID

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.shop_bot.application.assistant import ShopAssistant
from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.customers import CustomerFacts, ShopCustomers
from gorbusha.features.shop_bot.application.favorites import Favorites
from gorbusha.features.shop_bot.application.orders import ShopOrders
from gorbusha.features.shop_bot.application.sessions import ShopSessions
from gorbusha.features.shop_bot.application.settings import SettingsFacts, ShopSettingsService
from gorbusha.features.shop_bot.contracts.bot import BotSender, BotUpdate
from gorbusha.features.workspaces.contracts import AccountKind, PublicAccount


@dataclass(frozen=True, slots=True)
class Turn:
    """Everything one verified update acts with."""

    home: Home
    account_id: UUID
    kind: AccountKind
    customer: CustomerFacts
    settings: SettingsFacts
    account: PublicAccount
    update: BotUpdate
    sender: BotSender


@dataclass(frozen=True, slots=True)
class ShopParts:
    """The handler's collaborators, built once per process."""

    transactions: HomeTransactions
    ports: PortDirectory
    settings: ShopSettingsService
    catalog: ShopCatalog
    customers: ShopCustomers
    carts: Carts
    orders: ShopOrders
    sessions: ShopSessions
    favorites: Favorites | None = None
    assistant: ShopAssistant | None = None
    limiter: RateLimiter | None = None
    ai_daily: int = 20
