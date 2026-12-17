"""Market totals/facets cache: filters key the entry, bytes round-trip, corruption is a miss."""

from collections.abc import Sequence
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from gorbusha.core.cache.port import CacheKey
from gorbusha.features.catalog.application.market_counts import cached, counts_key, store
from gorbusha.features.catalog.application.market_facts import (
    MarketCategoryFacet,
    MarketFacets,
    MarketSupplierFacet,
    MarketTotals,
)
from gorbusha.features.catalog.application.market_query import MarketFilters, MarketSort


class DictCache:
    """An in-memory Cache double."""

    def __init__(self) -> None:
        self.values: dict[CacheKey, bytes] = {}

    async def get(self, key: CacheKey) -> bytes | None:
        return self.values.get(key)

    async def get_many(self, keys: Sequence[CacheKey]) -> list[bytes | None]:
        return [self.values.get(key) for key in keys]

    async def set(self, key: CacheKey, value: bytes, ttl: timedelta) -> None:
        del ttl
        self.values[key] = value

    async def delete(self, *keys: CacheKey) -> None:
        for key in keys:
            self.values.pop(key, None)


async def test_counts_round_trip_and_are_keyed_by_the_filter_set() -> None:
    cache = DictCache()
    supplier = uuid4()
    totals = MarketTotals(3, 1, Decimal("10.50"), Decimal("99.90"))
    facets = MarketFacets(
        (MarketCategoryFacet("phones", 3),),
        (MarketSupplierFacet(supplier, "Supplier", 3),),
        Decimal("10.50"),
        Decimal("99.90"),
    )
    filters = MarketFilters(query="iphone", categories=("phones",), sort=MarketSort.PRICE_ASC)

    await store(cache, filters, totals, facets)
    found = await cached(cache, filters)

    assert found == (totals, facets)
    assert counts_key(filters) != counts_key(
        MarketFilters(query="iphone", categories=("accessories",))
    )
    assert await cached(cache, MarketFilters(query="other")) is None


async def test_corrupt_cached_counts_read_as_a_miss() -> None:
    cache = DictCache()
    filters = MarketFilters()
    cache.values[counts_key(filters)] = b'{"broken":'

    assert await cached(cache, filters) is None
