"""The bulk catalogue endpoints (`/api/v2/catalog/bulk`, ADR 0089).

One request returns every row of the supplier catalogue or the store market. The body
is prepared and cached by the catalog slice; this module only serializes it on a
rebuild, negotiates gzip, answers conditional requests and reports the snapshot age.
"""

import asyncio
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.bulk_snapshot import CatalogSnapshots, Snapshot
from gorbusha.features.catalog.application.catalog_facts import CatalogPageFacts
from gorbusha.features.catalog.application.market_reads import MarketPageFacts
from gorbusha.features.catalog.channels.http.access import (
    AccountAccess,
    require_prices,
    require_store,
)
from gorbusha.features.catalog.channels.http.bulk_json import market_body, supplier_body
from gorbusha.features.catalog.channels.http.catalog_rows import (
    BestOfferOut,
    CatalogFacetsOut,
    CatalogRowOut,
    CatalogTotalsOut,
)
from gorbusha.features.catalog.channels.http.market import (
    MarketFacetsOut,
    MarketRowOut,
    MarketTotalsOut,
)

SNAPSHOT_CACHE_CONTROL = "private, max-age=0, must-revalidate"
SNAPSHOT_AGE_HEADER = "X-Catalog-Snapshot-Age"
SNAPSHOT_SOURCE_HEADER = "X-Catalog-Snapshot-Source"
SNAPSHOT_VERSION_HEADER = "X-Catalog-Snapshot-Version"
SNAPSHOT_ITEMS_HEADER = "X-Catalog-Snapshot-Items"


class CatalogBulkRowOut(CatalogRowOut):
    """One product with all its offers: the cabinet shows each as a line of its own."""

    offers: list[BestOfferOut]


class CatalogBulkOut(BaseModel):
    """Every product of the supplier's catalogue in one body."""

    items: list[CatalogBulkRowOut]
    totals: CatalogTotalsOut
    facets: CatalogFacetsOut


class MarketBulkOut(BaseModel):
    """Every supplier offer of the store market in one body."""

    items: list[MarketRowOut]
    totals: MarketTotalsOut
    facets: MarketFacetsOut


class HttpBulkSerializer:
    """The endpoint's exact body: the same shapes as a page, without a cursor."""

    def supplier(self, facts: CatalogPageFacts) -> bytes:
        """The supplier catalogue body."""
        return supplier_body(facts)

    def market(self, facts: MarketPageFacts) -> bytes:
        """The store market body."""
        return market_body(facts)


def build_bulk_router(
    snapshots: CatalogSnapshots,
    transactions: Transactions,
    ports: PortDirectory,
) -> APIRouter:
    """The supplier's catalogue and the store's market as one prepared body each."""
    router = APIRouter(prefix="/api/v2/catalog", tags=["catalog"])
    prices = require_prices(transactions, ports)
    store = require_store(transactions, ports)

    @router.get("/bulk", response_model=CatalogBulkOut)
    async def supplier_bulk(
        access: Annotated[AccountAccess, Depends(prices)],
        accept_encoding: Annotated[str | None, Header()] = None,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
    ) -> Response:
        """Every product of the supplier's catalogue, gzipped when the client asks."""
        snapshot = await snapshots.supplier(access.account_id)
        return await _snapshot_response(snapshot, accept_encoding, if_none_match)

    @router.get("/market/bulk", response_model=MarketBulkOut)
    async def market_bulk(
        access: Annotated[AccountAccess, Depends(store)],
        accept_encoding: Annotated[str | None, Header()] = None,
        if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
    ) -> Response:
        """Every supplier offer of the store's market, gzipped when the client asks."""
        snapshot = await snapshots.market()
        return await _snapshot_response(snapshot, accept_encoding, if_none_match)

    return router


async def _snapshot_response(
    snapshot: Snapshot, accept_encoding: str | None, if_none_match: str | None
) -> Response:
    """The body in the client's encoding, or 304 when its copy is this version."""
    headers = {
        "ETag": f'"{snapshot.version}"',
        "Cache-Control": SNAPSHOT_CACHE_CONTROL,
        "Vary": "Accept-Encoding",
        SNAPSHOT_VERSION_HEADER: snapshot.version,
        SNAPSHOT_AGE_HEADER: f"{snapshot.age_seconds:.3f}",
        SNAPSHOT_SOURCE_HEADER: snapshot.source,
        SNAPSHOT_ITEMS_HEADER: str(snapshot.items),
    }
    if _matches(if_none_match, snapshot.version):
        return Response(status_code=HTTPStatus.NOT_MODIFIED, headers=headers)
    if _gzip_accepted(accept_encoding):
        headers["Content-Encoding"] = "gzip"
        return Response(content=snapshot.gzipped, media_type="application/json", headers=headers)
    body = await asyncio.to_thread(snapshot.body)
    return Response(content=body, media_type="application/json", headers=headers)


def _matches(if_none_match: str | None, version: str) -> bool:
    """Whether the client's ETag is the current one; `*` matches any complete body."""
    if if_none_match is None:
        return False
    tags = {tag.strip().removeprefix("W/").strip('"') for tag in if_none_match.split(",")}
    return "*" in tags or version in tags


def _gzip_accepted(header: str | None) -> bool:
    """Gzip explicitly accepted and not disabled by `q=0`."""
    if header is None:
        return False
    for part in header.split(","):
        token, _, attributes = part.partition(";")
        if token.strip().lower() != "gzip":
            continue
        for attribute in attributes.split(";"):
            key, _, value = attribute.strip().partition("=")
            if key.lower() == "q":
                try:
                    return float(value) > 0
                except ValueError:
                    return True
        return True
    return False
