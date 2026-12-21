"""The platform's brand dictionary for other slices: which brand a product name names."""

from functools import lru_cache

from gorbusha.features.catalog.domain.price_intake.products import infer_brand

# Выгрузка витрины спрашивает бренд у тысяч названий подряд, а словарь — сотни регулярных
# выражений: одно и то же название не разбирается дважды.
NAME_CACHE_SIZE = 16_384


@lru_cache(maxsize=NAME_CACHE_SIZE)
def brand_in_name(name: str) -> str | None:
    """The canonical brand a product name names, read as price lists are; None when unknown."""
    return infer_brand(name)
