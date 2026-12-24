"""The bulk response bodies as compact JSON built from the read facts.

Pydantic models document these bodies in OpenAPI, but constructing 2 900 validated
models on every cache miss costs more than reading PostgreSQL. The dictionaries here
follow the same field names; a test validates the output against the documented model.
"""

import json
from collections.abc import Iterable, Mapping
from datetime import datetime
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

from gorbusha.features.catalog.application.catalog_facts import (
    BestOfferFacts,
    CatalogPageFacts,
    CatalogRowFacts,
)
from gorbusha.features.catalog.application.market_reads import (
    MarketOfferFacts,
    MarketPageFacts,
    MarketRowFacts,
    SupplierFacts,
)


def supplier_body(facts: CatalogPageFacts) -> bytes:
    """The supplier catalogue in one compact JSON body."""
    summary = {
        "totals": {
            "products": facts.totals.products,
            "offers": facts.totals.offers,
            "in_stock": facts.totals.in_stock,
            "out_of_stock": facts.totals.out_of_stock,
        },
        "facets": {
            "categories": [
                {"value": item.value, "count": item.count} for item in facts.facets.categories
            ],
            "vendors": [
                {"value": item.value, "label": item.label, "count": item.count}
                for item in facts.facets.vendors
            ],
        },
    }
    return _body(map(_row, facts.items), summary)


def market_body(facts: MarketPageFacts) -> bytes:
    """The whole store market in one compact JSON body."""
    summary = {
        "totals": {
            "products": facts.totals.products,
            "suppliers": facts.totals.suppliers,
            "min_price": facts.totals.min_price,
            "max_price": facts.totals.max_price,
        },
        "facets": {
            "categories": [
                {"value": item.value, "count": item.count} for item in facts.facets.categories
            ],
            "suppliers": [
                {"value": item.value, "label": item.label, "count": item.count}
                for item in facts.facets.suppliers
            ],
            "min_price": facts.facets.min_price,
            "max_price": facts.facets.max_price,
        },
    }
    return _body(map(_market_row, facts.items), summary)


def _row(fact: CatalogRowFacts) -> dict[str, Any]:
    return {
        "key": fact.key,
        "name": fact.name,
        "brand": fact.brand,
        "storage": fact.storage,
        "color": fact.color,
        "category": fact.category,
        "preferred_price_list_id": fact.preferred_price_list_id,
        "preferred_place": fact.preferred_place,
        "country_preferences": dict(fact.country_preferences),
        "offers_count": fact.offers_count,
        "overlap_vendors": fact.overlap_vendors,
        "best_offer": _best(fact.best_offer),
        "purchase": fact.purchase,
        "sale": fact.sale,
        "margin": fact.margin,
        "margin_percent": fact.margin_percent,
        "markup": {
            "kind": fact.markup_kind,
            "value": fact.markup_value,
            "source": fact.markup_source,
        },
        "stock": fact.stock,
        "updated_at": fact.updated_at,
        "offers": [_best(offer) for offer in fact.offers],
    }


def _best(fact: BestOfferFacts) -> dict[str, Any]:
    return {
        "id": fact.id,
        "price_list_id": fact.price_list_id,
        "vendor_id": fact.vendor_id,
        "vendor": fact.vendor,
        "country": fact.country,
        "category_emoji": fact.category_emoji,
        "place_key": fact.place_key,
        "price": fact.price,
        "stock": fact.stock,
        "sku": fact.sku,
        "uploaded_at": fact.uploaded_at,
    }


def _market_row(fact: MarketRowFacts) -> dict[str, Any]:
    return {
        "listing_id": fact.listing_id,
        "catalog_product_id": fact.catalog_product_id,
        "key": fact.key,
        "name": fact.name,
        "brand": fact.brand,
        "storage": fact.storage,
        "color": fact.color,
        "sameness": fact.sameness,
        "category": fact.category,
        "price": fact.price,
        "stock": fact.stock,
        "supplier": _supplier(fact.supplier),
        "offers_count": fact.offers_count,
        "supplier_count": fact.supplier_count,
        "updated_at": fact.updated_at,
        "offers": [_offer(item) for item in fact.offers],
    }


def _supplier(fact: SupplierFacts) -> dict[str, Any]:
    return {
        "id": fact.id,
        "name": fact.name,
        "city": fact.city,
        "rating": fact.rating,
        "min_order": fact.min_order,
        "status": fact.status,
    }


def _offer(fact: MarketOfferFacts) -> dict[str, Any]:
    return {
        "id": fact.id,
        "price": fact.price,
        "stock": fact.stock,
        "sku": fact.sku,
        "country": fact.country,
        "category_emoji": fact.category_emoji,
        "uploaded_at": fact.uploaded_at,
    }


def _body(items: Iterable[dict[str, Any]], summary: Mapping[str, object]) -> bytes:
    """`{"items": […], …summary}`; a row is encoded as it comes, so the rows' dictionaries
    never exist all at once: for 12 000 products they take tens of megabytes."""
    rows = b",".join(_encode(item) for item in items)
    return b'{"items":[' + rows + b"]," + _encode(summary).removeprefix(b"{")


def _encode(payload: object) -> bytes:
    return _ENCODER.encode(payload).encode()


def _default(value: object) -> str:
    """Pydantic's JSON spelling: decimals as strings, UTC instants ending in `Z`."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        text = value.isoformat()
        return f"{text[:-6]}Z" if text.endswith("+00:00") else text
    message = f"тип {type(value).__name__} не сериализуется в снимок каталога"
    raise TypeError(message)


_ENCODER: Final = json.JSONEncoder(default=_default, ensure_ascii=False, separators=(",", ":"))
