"""Adding one catalogue product to the buyer's basket."""

import asyncio

from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.favorites import Favorites
from gorbusha.features.shop_bot.application.reply import notify, reply
from gorbusha.features.shop_bot.application.screens import product_card
from gorbusha.features.shop_bot.contracts.bot import BotSender, BotTarget
from gorbusha.features.shop_bot.domain.products import ShopProduct

ADDED_SECONDS = 0.5
# Задачи возврата кнопки держим до конца, иначе сборщик может отменить их на полпути.
_TASKS: set[asyncio.Task[None]] = set()


async def add_product(
    turn: Turn, catalog: ShopCatalog, carts: Carts, favorites: Favorites, data: str
) -> None:
    raw = data[4:]
    ref, _, country = raw.partition(":")
    product = await catalog.product(turn.account_id, turn.kind, ref)
    if product is None:
        await notify(turn, "Товар не найден.")
        return
    if country:
        product = await catalog.country_product(turn.account_id, turn.kind, ref, country)
        if product is None:
            await notify(turn, "Предложение этой страны не найдено.")
            return
    change = await carts.add(turn.account_id, turn.customer.id, product)
    favorite = await favorites.has(turn.account_id, turn.customer.id, product.ref)
    notice = f"Доступно {max(0, product.stock)} шт." if change.limited else None
    text, keyboard = product_card(
        product, favorite=favorite, added=not change.limited, add_notice=notice
    )
    if turn.update.message_id is not None:
        target = BotTarget(turn.account_id, turn.update.chat_id)
        await turn.sender.edit(target, turn.update.message_id, text, keyboard)
        task = asyncio.create_task(
            restore_added(turn.sender, target, turn.update.message_id, product, favorite=favorite)
        )
        _TASKS.add(task)
        task.add_done_callback(_TASKS.discard)
        return
    await reply(turn, text, keyboard)


async def restore_added(
    sender: BotSender,
    target: BotTarget,
    message_id: int,
    product: ShopProduct,
    *,
    favorite: bool,
) -> None:
    await asyncio.sleep(ADDED_SECONDS)
    text, keyboard = product_card(product, favorite=favorite)
    await sender.edit(target, message_id, text, keyboard)
