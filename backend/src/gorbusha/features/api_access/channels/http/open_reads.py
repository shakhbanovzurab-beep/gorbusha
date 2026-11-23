"""The read side of the open API (`/v1/open`, G5.2)."""

from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.authentication import (
    ApiKeyPrincipal,
)
from gorbusha.features.api_access.channels.http.logging import logged_route
from gorbusha.features.api_access.channels.http.open_access import OpenGuard, require_scope
from gorbusha.features.api_access.domain.keys import ApiScope
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG, OpenProductFilter
from gorbusha.features.orders.contracts.open import OPEN_ORDERS, OpenOrderFilter
from gorbusha.features.sales.contracts.open import OPEN_SALES


class SupplierRefOut(BaseModel):
    id: UUID
    name: str


class ProductQueryIn(BaseModel):
    """The open catalogue's filters; in the URL, not the body."""

    query: Annotated[str | None, Field(max_length=200)] = None
    supplier_id: UUID | None = None
    category: Annotated[str | None, Field(max_length=120)] = None
    limit: Annotated[int, Field(ge=1, le=200)] = 50
    cursor: Annotated[str | None, Field(max_length=256)] = None


class ProductOut(BaseModel):
    id: UUID
    sku: str | None
    name: str
    brand: str
    price: Decimal
    currency: str
    stock: int | None
    supplier: SupplierRefOut
    updated_at: datetime


class ProductPageOut(BaseModel):
    items: list[ProductOut]
    next_cursor: str | None


class StockOut(BaseModel):
    sku: str | None
    stock: int | None
    updated_at: datetime


class StockPageOut(BaseModel):
    items: list[StockOut]


class PriceOut(BaseModel):
    sku: str | None
    price: Decimal
    supplier_id: UUID
    updated_at: datetime


class PricePageOut(BaseModel):
    items: list[PriceOut]
    next_cursor: str | None


class PartnerOut(BaseModel):
    id: UUID
    name: str
    city: str
    rating: Decimal | None = None
    delivery_days: int | None = None
    min_order: int | None = None


class PartnerPageOut(BaseModel):
    items: list[PartnerOut]
    next_cursor: str | None


class StoreOut(BaseModel):
    id: UUID
    name: str
    city: str
    orders_30d: int
    total_30d: Decimal


class StorePageOut(BaseModel):
    items: list[StoreOut]
    next_cursor: str | None


class OpenOrderOut(BaseModel):
    id: UUID
    number: str
    store_id: UUID
    supplier_id: UUID
    status: str
    total: Decimal
    currency: str
    created_at: datetime
    updated_at: datetime


class OpenOrderPageOut(BaseModel):
    items: list[OpenOrderOut]
    next_cursor: str | None


class OpenSaleOut(BaseModel):
    id: UUID
    number: str
    store_id: UUID
    channel: str
    status: str
    total: Decimal
    occurred_at: datetime


class OpenSalePageOut(BaseModel):
    items: list[OpenSaleOut]
    next_cursor: str | None


def build_open_catalog_router(guard: OpenGuard, ports: PortDirectory) -> APIRouter:
    """Products, stock, prices and the supplier directory by scope."""
    router = APIRouter(prefix="/v1/open", tags=["open-api"], route_class=logged_route(guard.logs))
    catalog_key = Annotated[ApiKeyPrincipal, Depends(require_scope(guard, ApiScope.CATALOG_READ))]
    stock_key = Annotated[ApiKeyPrincipal, Depends(require_scope(guard, ApiScope.STOCK_READ))]

    @router.get("/catalog/products")
    async def products(
        key: catalog_key,
        filters: Annotated[ProductQueryIn, Query()],
    ) -> ProductPageOut:
        page = await ports.get(OPEN_CATALOG).products(
            key.home,
            key.account_id,
            key.kind.value,
            OpenProductFilter(
                filters.query,
                filters.supplier_id,
                filters.category,
                filters.limit,
                filters.cursor,
            ),
        )
        return ProductPageOut(
            items=[
                ProductOut(
                    id=item.product_id,
                    sku=item.sku,
                    name=item.name,
                    brand=item.brand,
                    price=item.price,
                    currency=item.currency,
                    stock=item.stock,
                    supplier=SupplierRefOut(id=item.supplier_id, name=item.supplier_name),
                    updated_at=item.updated_at,
                )
                for item in page.items
            ],
            next_cursor=page.next_cursor,
        )

    @router.get("/catalog/stock")
    async def stock(
        key: stock_key,
        sku: Annotated[str, Query(max_length=2000)] = "",
    ) -> StockPageOut:
        items = await ports.get(OPEN_CATALOG).stock(
            key.home,
            key.account_id,
            key.kind.value,
            tuple(part for part in sku.split(",") if part.strip()),
        )
        return StockPageOut(
            items=[
                StockOut(sku=item.sku, stock=item.stock, updated_at=item.updated_at)
                for item in items
            ]
        )

    return router


def build_open_prices_router(guard: OpenGuard, ports: PortDirectory) -> APIRouter:
    """Purchase prices and the supplier directory by scope."""
    router = APIRouter(prefix="/v1/open", tags=["open-api"], route_class=logged_route(guard.logs))
    prices_key = Annotated[ApiKeyPrincipal, Depends(require_scope(guard, ApiScope.PRICES_READ))]
    suppliers_key = Annotated[
        ApiKeyPrincipal, Depends(require_scope(guard, ApiScope.SUPPLIERS_READ))
    ]

    @router.get("/prices")
    async def prices(
        key: prices_key,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        cursor: Annotated[str | None, Query(max_length=256)] = None,
    ) -> PricePageOut:
        items, next_cursor = await ports.get(OPEN_CATALOG).prices(
            key.home, key.account_id, key.kind.value, limit=limit, cursor=cursor
        )
        return PricePageOut(
            items=[
                PriceOut(
                    sku=item.sku,
                    price=item.price,
                    supplier_id=item.supplier_id,
                    updated_at=item.updated_at,
                )
                for item in items
            ],
            next_cursor=next_cursor,
        )

    @router.get("/suppliers")
    async def suppliers(
        key: suppliers_key,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        cursor: Annotated[str | None, Query(max_length=256)] = None,
    ) -> PartnerPageOut:
        if key.kind.value != "store":
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        items, next_cursor = await ports.get(OPEN_CATALOG).suppliers(
            key.home, limit=limit, cursor=cursor
        )
        return PartnerPageOut(
            items=[
                PartnerOut(
                    id=item.id,
                    name=item.name,
                    city=item.city,
                    rating=item.rating,
                    delivery_days=item.delivery_days,
                    min_order=item.min_order,
                )
                for item in items
            ],
            next_cursor=next_cursor,
        )

    return router


def build_open_stores_router(guard: OpenGuard, ports: PortDirectory) -> APIRouter:
    """The supplier's client stores."""
    router = APIRouter(prefix="/v1/open", tags=["open-api"], route_class=logged_route(guard.logs))
    stores_key = Annotated[ApiKeyPrincipal, Depends(require_scope(guard, ApiScope.STORES_READ))]

    @router.get("/stores")
    async def stores(
        key: stores_key,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        cursor: Annotated[str | None, Query(max_length=256)] = None,
    ) -> StorePageOut:
        if key.kind.value != "supplier":
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        items, next_cursor = await ports.get(OPEN_ORDERS).stores(
            key.home, key.account_id, limit=limit, cursor=cursor
        )
        return StorePageOut(
            items=[
                StoreOut(
                    id=item.id,
                    name=item.name,
                    city=item.city,
                    orders_30d=item.orders_30d,
                    total_30d=item.total_30d,
                )
                for item in items
            ],
            next_cursor=next_cursor,
        )

    return router


def build_open_orders_router(guard: OpenGuard, ports: PortDirectory) -> APIRouter:
    """One side's orders."""
    router = APIRouter(prefix="/v1/open", tags=["open-api"], route_class=logged_route(guard.logs))
    orders_key = Annotated[ApiKeyPrincipal, Depends(require_scope(guard, ApiScope.ORDERS_READ))]

    @router.get("/orders")
    async def list_orders(
        key: orders_key,
        status: Annotated[str | None, Query(max_length=32)] = None,
        since: datetime | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        cursor: Annotated[str | None, Query(max_length=256)] = None,
    ) -> OpenOrderPageOut:
        page = await ports.get(OPEN_ORDERS).list(
            key.home,
            key.account_id,
            key.kind.value,
            OpenOrderFilter(status, since, limit, cursor),
        )
        return OpenOrderPageOut(
            items=[
                OpenOrderOut(
                    id=item.id,
                    number=item.number,
                    store_id=item.store_id,
                    supplier_id=item.supplier_id,
                    status=item.status,
                    total=item.total,
                    currency=item.currency,
                    created_at=item.created_at,
                    updated_at=item.updated_at,
                )
                for item in page.items
            ],
            next_cursor=page.next_cursor,
        )

    return router


def build_open_sales_router(guard: OpenGuard, ports: PortDirectory) -> APIRouter:
    """A store's sales."""
    router = APIRouter(prefix="/v1/open", tags=["open-api"], route_class=logged_route(guard.logs))
    sales_key = Annotated[ApiKeyPrincipal, Depends(require_scope(guard, ApiScope.SALES_READ))]

    @router.get("/sales")
    async def list_sales(
        key: sales_key,
        since: datetime | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        cursor: Annotated[str | None, Query(max_length=256)] = None,
    ) -> OpenSalePageOut:
        if key.kind.value != "store":
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        page = await ports.get(OPEN_SALES).list(
            key.home, key.account_id, since=since, limit=limit, cursor=cursor
        )
        return OpenSalePageOut(
            items=[
                OpenSaleOut(
                    id=item.id,
                    number=item.number,
                    store_id=item.store_id,
                    channel=item.channel,
                    status=item.status,
                    total=item.total,
                    occurred_at=item.occurred_at,
                )
                for item in page.items
            ],
            next_cursor=page.next_cursor,
        )

    return router
