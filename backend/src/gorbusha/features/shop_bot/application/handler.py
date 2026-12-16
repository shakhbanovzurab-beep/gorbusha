"""The public showcase conversation: catalogue, basket, checkout and manager actions."""

from collections.abc import Awaitable, Callable
from uuid import UUID

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.shop_bot.application.commands import SHOP_COMMANDS, slash_command
from gorbusha.features.shop_bot.application.context import ShopParts, Turn
from gorbusha.features.shop_bot.application.expiring import cancel_delete
from gorbusha.features.shop_bot.application.favorites import Favorites
from gorbusha.features.shop_bot.application.flow_assistant import AssistantFlow, AssistantParts
from gorbusha.features.shop_bot.application.flow_cart import CartFlow
from gorbusha.features.shop_bot.application.flow_catalog import CatalogFlow
from gorbusha.features.shop_bot.application.flow_checkout import CheckoutFlow
from gorbusha.features.shop_bot.application.flow_excel import ExcelFlow
from gorbusha.features.shop_bot.application.flow_favorites import FavoriteFlow
from gorbusha.features.shop_bot.application.flow_manager import ManagerFlow
from gorbusha.features.shop_bot.application.flow_profile import ProfileFlow
from gorbusha.features.shop_bot.application.menu_screens import main_menu
from gorbusha.features.shop_bot.application.reply import reply
from gorbusha.features.shop_bot.application.screens import contact, customer_orders
from gorbusha.features.shop_bot.application.search_mode import is_searching, preserves_search
from gorbusha.features.shop_bot.application.settings import SettingsFacts
from gorbusha.features.shop_bot.contracts.bot import (
    BotButton,
    BotCommand,
    BotSender,
    BotTarget,
    BotUpdate,
)
from gorbusha.features.workspaces.contracts import (
    PUBLIC_ACCOUNT_READER,
    AccountStatus,
    PublicAccount,
)

CHECKOUT = frozenset({"name", "phone", "address", "confirm"})


class ShopHandler:
    """One update at a time, scoped to the account that owns the bot."""

    def __init__(self, parts: ShopParts) -> None:
        self._transactions = parts.transactions
        self._ports = parts.ports
        self._settings = parts.settings
        self._customers = parts.customers
        self._sessions = parts.sessions
        self._orders = parts.orders
        self._favorites = parts.favorites or Favorites(parts.transactions)
        self._catalog = CatalogFlow(parts.catalog, parts.carts, self._favorites, parts.sessions)
        self._favorite = FavoriteFlow(self._favorites, parts.catalog)
        self._cart = CartFlow(parts.carts, parts.catalog, parts.sessions)
        self._checkout = CheckoutFlow(
            parts.carts, parts.catalog, parts.customers, parts.orders, parts.sessions
        )
        self._profile = ProfileFlow(parts.customers, parts.sessions)
        self._manager = ManagerFlow(parts.orders)
        self._excel = ExcelFlow(parts.catalog, parts.carts)
        self._assistant = AssistantFlow(
            AssistantParts(
                parts.assistant,
                parts.catalog,
                parts.customers,
                parts.sessions,
                parts.limiter,
                parts.ai_daily,
            )
        )

    async def handle(self, account_id: UUID, update: BotUpdate, sender: BotSender) -> bool:
        settings = await self._settings.read(account_id)
        if not settings.enabled:
            return False
        account = await self._account(account_id)
        if account is None or account.status is not AccountStatus.ACTIVE:
            return True
        customer = await self._customers.touch(account_id, update.user)
        turn = Turn(account_id, account.kind, customer, settings, account, update, sender)
        if update.callback_id:
            await sender.answer(_target(turn), update.callback_id)
            await self._callback(turn)
            return True
        if self._private(update, settings):
            if update.document is not None and update.chat_type == "private":
                await self._sessions.clear(turn.account_id, turn.update.user.id)
                await self._excel.receive(turn, update.document)
            else:
                await self._message(turn)
        return True

    async def menu_commands(self, account_id: UUID) -> tuple[BotCommand, ...] | None:
        settings = await self._settings.read(account_id)
        return SHOP_COMMANDS if settings.enabled else None

    async def _message(self, turn: Turn) -> None:
        text = (turn.update.text or "").strip()
        command = slash_command(text)
        if command == "/start":
            await self._sessions.clear(turn.account_id, turn.update.user.id)
            if not await self._profile.start(turn):
                await self._menu(turn, "")
            return
        actions: dict[str, Callable[[Turn, str], Awaitable[None]]] = {
            "/catalog": self._catalog.catalog,
            "/search": self._ask_search,
            "/favorites": self._favorite.show,
            "/cart": self._cart.cart,
            "/orders": self._show_orders,
            "/profile": self._profile.show,
            "/contact": self._contact,
        }
        action = actions.get(command)
        if action is not None:
            await self._sessions.clear(turn.account_id, turn.update.user.id)
            await action(turn, "")
            return
        session = await self._sessions.get(turn.account_id, turn.update.user.id)
        if session is not None and session.state in CHECKOUT:
            await self._checkout.step(turn, session)
            return
        if session is not None and session.state.startswith("profile_"):
            await self._profile.step(turn, session)
            return
        if text.startswith("/") or not text:
            await self._menu(turn, "")
            return
        if is_searching(session):
            if self._assistant.active(turn):
                await self._assistant.question(turn, text)
            else:
                await self._catalog.search(turn, text, persistent=True)
            return
        await self._catalog.search(turn, text, persistent=False)

    async def _callback(self, turn: Turn) -> None:
        data = turn.update.callback_data or ""
        if turn.update.message_id is not None:
            cancel_delete(turn.account_id, turn.update.chat_id, turn.update.message_id)
        if not preserves_search(data):
            session = await self._sessions.get(turn.account_id, turn.update.user.id)
            if is_searching(session):
                await self._sessions.clear(turn.account_id, turn.update.user.id)
        exact = {
            "menu": self._menu,
            "catalog": self._catalog.catalog,
            "all": self._catalog.all,
            "prev": self._catalog.previous,
            "search": self._ask_search,
            "search:exit": self._search_exit,
            "download": self._excel.download,
            "upload": self._excel.upload,
            "categories": self._catalog.catalog,
            "next": self._catalog.next,
            "cart": self._cart.cart,
            "clearcart": self._cart.clear,
            "checkout": self._checkout.start,
            "profile": self._profile.show,
            "cancel": self._cart.cancel,
            "place": self._checkout.place,
            "orders": self._show_orders,
            "contact": self._contact,
            "ai": self._assistant.ask,
            "favorites": self._favorite.show,
            "noop": self._noop,
        }
        if data in exact:
            await exact[data](turn, data)
            return
        for prefix, method in (
            ("cat:", self._catalog.category),
            ("fam:", self._catalog.family),
            ("sort:", self._catalog.sort),
            ("co:", self._catalog.country),
            ("p:", self._catalog.product),
            ("add:", self._catalog.add),
            ("cp:", self._cart.page),
            ("ci:", self._cart.change),
            ("m:", self._manager.manager),
            ("ai:", self._assistant.consent),
            ("fav:+:", self._favorite.add),
            ("fav:-:", self._favorite.remove),
            ("profile:", self._profile.edit),
        ):
            if data.startswith(prefix):
                await method(turn, data)
                return

    async def _menu(self, turn: Turn, data: str) -> None:
        del data
        await self._sessions.clear(turn.account_id, turn.update.user.id)
        text, keyboard = main_menu(turn.settings)
        await reply(turn, text, keyboard)

    async def _search_exit(self, turn: Turn, data: str) -> None:
        del data
        await self._menu(turn, "")

    async def _noop(self, turn: Turn, data: str) -> None:
        del turn, data

    async def _ask_search(self, turn: Turn, data: str) -> None:
        del data
        await self._assistant.search(turn)

    async def _show_orders(self, turn: Turn, data: str) -> None:
        del data
        orders = await self._orders.for_customer(turn.account_id, turn.customer.id)
        await reply(
            turn,
            customer_orders(orders),
            ((BotButton("← В меню", data="menu"),),),
        )

    async def _contact(self, turn: Turn, data: str) -> None:
        del data
        text, keyboard = contact(turn.settings)
        await reply(turn, text, keyboard)

    async def _account(self, account_id: UUID) -> PublicAccount | None:
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            return await self._ports.get(PUBLIC_ACCOUNT_READER).public_account(session, account_id)

    @staticmethod
    def _private(update: BotUpdate, settings: SettingsFacts) -> bool:
        return update.chat_type == "private" or str(update.chat_id) == settings.manager_chat_id


def _target(turn: Turn) -> BotTarget:
    return BotTarget(turn.account_id, turn.update.chat_id)
