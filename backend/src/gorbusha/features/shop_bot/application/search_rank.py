"""Relevance ranking and price filtering over the visible showcase catalogue."""

import re
from typing import TYPE_CHECKING

from gorbusha.features.shop_bot.application.search_lexicon import SYNONYM_GROUPS
from gorbusha.features.shop_bot.application.search_plan import SearchPlan

if TYPE_CHECKING:
    from gorbusha.features.shop_bot.application.catalog import ShopProduct


def search_products(
    products: tuple[ShopProduct, ...], plan: SearchPlan, *, limit: int
) -> tuple[ShopProduct, ...]:
    """Filter and rank the visible products for one structured query."""
    if _bounds_inverted(plan):
        return ()
    filtered = [product for product in products if _eligible(product, plan)]
    ordered = _ordered(filtered, plan)
    size = 1 if plan.extreme else max(1, min(limit, len(ordered)))
    return tuple(ordered[:size])


def _bounds_inverted(plan: SearchPlan) -> bool:
    return (
        plan.min_price is not None
        and plan.max_price is not None
        and plan.min_price > plan.max_price
    )


def _eligible(product: ShopProduct, plan: SearchPlan) -> bool:
    if plan.min_price is not None and product.price < plan.min_price:
        return False
    if plan.max_price is not None and product.price > plan.max_price:
        return False
    return not plan.in_stock or product.stock > 0


def _ordered(items: list[ShopProduct], plan: SearchPlan) -> list[ShopProduct]:
    if not plan.tokens:
        return _price_order(items, plan.order)
    scored = []
    for product in items:
        matched, score = _score(product, plan.tokens)
        if matched:
            scored.append((product, matched, score))
    strict = [entry for entry in scored if entry[1] == len(plan.tokens)]
    if not strict:
        return [
            entry[0] for entry in sorted(scored, key=lambda item: _partial_key(item, plan.order))
        ]
    if plan.order:
        return _price_order([entry[0] for entry in strict], plan.order)
    return [
        entry[0]
        for entry in sorted(
            strict, key=lambda item: (-item[2], item[0].name.casefold(), item[0].sku)
        )
    ]


def _price_order(items: list[ShopProduct], order: str) -> list[ShopProduct]:
    if order == "desc":
        return sorted(items, key=lambda item: (-item.price, item.name.casefold(), item.sku))
    if order == "asc":
        return sorted(items, key=lambda item: (item.price, item.name.casefold(), item.sku))
    return items


def _partial_key(entry: tuple[ShopProduct, int, int], order: str) -> tuple[object, ...]:
    product, matched, score = entry
    if order == "desc":
        return (-matched, -score, -product.price, product.name.casefold(), product.sku)
    if order == "asc":
        return (-matched, -score, product.price, product.name.casefold(), product.sku)
    return (-matched, -score, product.name.casefold(), product.sku)


def _score(product: ShopProduct, tokens: tuple[str, ...]) -> tuple[int, int]:
    haystack = _normalize(
        " ".join(
            (
                product.name,
                product.sku,
                product.brand,
                product.category,
                product.model,
                product.storage,
                product.color,
                product.country,
                " ".join(product.countries),
            )
        )
    )
    words = tuple(set(re.findall(r"[a-zа-я0-9]+", haystack)))
    matched = 0
    total = 0
    for token in tokens:
        score = _token_score(token, haystack, words)
        if score:
            matched += 1
            total += score
    return matched, total


def _token_score(token: str, haystack: str, words: tuple[str, ...]) -> int:
    return max(_variant_score(variant, haystack, words) for variant in _variants(token))


def _variant_score(variant: str, haystack: str, words: tuple[str, ...]) -> int:
    if variant in words:
        return 100
    if variant in haystack:
        return 75 if len(variant) >= 3 else 55
    if len(variant) >= 3 and any(word.startswith(variant) for word in words if len(word) >= 3):
        return 50
    if len(variant) >= 4 and not variant.isdigit():
        return _fuzzy_score(variant, words)
    return 0


def _fuzzy_score(variant: str, words: tuple[str, ...]) -> int:
    limit = 1 if len(variant) < 7 else 2
    for word in words:
        if abs(len(word) - len(variant)) > limit or word in variant or variant in word:
            continue
        if _distance(variant, word) <= limit:
            return 35 if limit == 1 else 25
    return 0


def _variants(token: str) -> tuple[str, ...]:
    for group in SYNONYM_GROUPS:
        if token in group:
            return group
    return (token,)


def _distance(first: str, second: str) -> int:
    previous_previous = list(range(len(second) + 1))
    previous = list(range(len(second) + 1))
    for index, char in enumerate(first, start=1):
        current = [index]
        for offset, other in enumerate(second, start=1):
            value = min(
                previous[offset] + 1,
                current[offset - 1] + 1,
                previous[offset - 1] + (char != other),
            )
            if (
                index > 1
                and offset > 1
                and char == second[offset - 2]
                and first[index - 2] == other
            ):
                value = min(value, previous_previous[offset - 2] + 1)
            current.append(value)
        previous_previous, previous = previous, current
    return previous[-1]


def _normalize(value: str) -> str:
    return " ".join(value.casefold().replace("ё", "е").split())
