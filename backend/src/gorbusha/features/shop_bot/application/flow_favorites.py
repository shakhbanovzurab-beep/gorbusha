"""The buyer's favorites screen and its two actions."""

from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.favorites import Favorites
from gorbusha.features.shop_bot.application.live_prices import live_products
from gorbusha.features.shop_bot.application.reply import reply
from gorbusha.features.shop_bot.application.screens import favorites as favorites_screen
from gorbusha.features.shop_bot.application.screens import product_card


class FavoriteFlow:
    """Lists the favorites and adds or removes the goods of the cards."""

    def __init__(self, favorites: Favorites, catalog: ShopCatalog) -> None:
        self._favorites = favorites
        self._catalog = catalog

    async def show(self, turn: Turn, data: str) -> None:
        del data
        saved = await self._favorites.list(turn.account_id, turn.customer.id)
        products = await live_products(self._catalog, turn.account_id, turn.kind, saved)
        text, keyboard = favorites_screen(products)
        await reply(turn, text, keyboard)

    async def add(self, turn: Turn, data: str) -> None:
        ref = data.split(":", 2)[2]
        product = await self._catalog.product(turn.account_id, turn.kind, ref)
        if product is None:
            await reply(turn, "Товар не найден.", ())
            return
        await self._favorites.add(turn.account_id, turn.customer.id, product)
        text, keyboard = product_card(product, favorite=True, back="favorites")
        await reply(turn, text, keyboard)

    async def remove(self, turn: Turn, data: str) -> None:
        ref = data.split(":", 2)[2]
        await self._favorites.remove(turn.account_id, turn.customer.id, ref)
        product = await self._catalog.product(turn.account_id, turn.kind, ref)
        if product is None:
            await self.show(turn, "")
            return
        text, keyboard = product_card(product, favorite=False, back="favorites")
        await reply(turn, text, keyboard)
