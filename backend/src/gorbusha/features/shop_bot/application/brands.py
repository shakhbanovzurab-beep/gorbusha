"""Brand labels used to split the Telegram catalogue Excel export by brand."""

from typing import Final

from gorbusha.features.catalog.contracts.brands import brand_in_name
from gorbusha.features.shop_bot.application.catalog import ShopProduct

OTHER_BRAND: Final = "Другое"


def brand_of(product: ShopProduct) -> str:
    """The product's brand for its Excel sheet.

    A supplier listing carries its brand; a store's own item has none, so its name is read
    with the platform's brand dictionary, the same one price lists are read with.
    """
    explicit = product.brand.strip()
    if explicit:
        return explicit
    return brand_in_name(product.name.strip()) or OTHER_BRAND
