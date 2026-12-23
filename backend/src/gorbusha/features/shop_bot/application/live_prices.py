"""The buyer's saved goods at the store's prices of this moment.

A basket and the favorites keep a snapshot of each good, taken when the buyer saved it. The
store's markup or price list may have moved since, so what the buyer sees is read live and
the snapshot stands in only for a good the store no longer offers. A supplier's basket keeps
its snapshot until the checkout, which reads every line live.
"""

from collections.abc import Sequence
from dataclasses import replace
from uuid import UUID

from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.domain.products import ShopProduct
from gorbusha.features.shop_bot.domain.shop import CartLine
from gorbusha.features.workspaces.contracts import AccountKind


async def live_lines(
    catalog: ShopCatalog, account_id: UUID, kind: AccountKind, lines: tuple[CartLine, ...]
) -> tuple[CartLine, ...]:
    """The basket lines with the goods' current names and prices."""
    products = await _live(catalog, account_id, kind, [line.ref for line in lines])
    return tuple(
        line
        if (product := products.get(line.ref)) is None
        else replace(line, sku=product.sku, name=product.name, price=product.price)
        for line in lines
    )


async def live_products(
    catalog: ShopCatalog, account_id: UUID, kind: AccountKind, saved: tuple[ShopProduct, ...]
) -> tuple[ShopProduct, ...]:
    """The saved goods as the storefront shows them now."""
    products = await _live(catalog, account_id, kind, [item.ref for item in saved])
    return tuple(products.get(item.ref, item) for item in saved)


async def _live(
    catalog: ShopCatalog, account_id: UUID, kind: AccountKind, refs: Sequence[str]
) -> dict[str, ShopProduct]:
    if kind is not AccountKind.STORE or not refs:
        return {}
    return await catalog.live(account_id, kind, refs)
