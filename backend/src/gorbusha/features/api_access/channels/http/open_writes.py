"""The write side of the open API (`/v1/open`, G5.3)."""

from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.idempotency.http import IdempotencyKeyHeader
from gorbusha.core.idempotency.ledger import fingerprint_of
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.authentication import (
    ApiKeyPrincipal,
)
from gorbusha.features.api_access.application.idempotency import (
    IdempotentWrite,
    OpenIdempotency,
)
from gorbusha.features.api_access.channels.http.logging import logged_route
from gorbusha.features.api_access.channels.http.open_access import OpenGuard, require_scope
from gorbusha.features.api_access.channels.http.open_reads import (
    OpenOrderOut,
    OpenSaleOut,
    PriceOut,
    StockOut,
)
from gorbusha.features.api_access.domain.keys import ApiScope
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.orders.contracts.open import (
    OPEN_ORDERS,
    OpenOrder,
    OpenOrderChange,
    OpenOrderDraft,
    OpenOrderLine,
)
from gorbusha.features.sales.contracts import (
    SaleChannel,
    SaleDraft,
    SaleLine,
    SaleStatus,
)
from gorbusha.features.sales.contracts.open import OPEN_SALES, OpenSale


class PriceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    price: Annotated[Decimal, Field(gt=0)]


class StockIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stock: Annotated[int, Field(ge=0, le=1_000_000)]


class OrderLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: Annotated[str, Field(min_length=1, max_length=120)]
    quantity: Annotated[int, Field(ge=1, le=9999)]


class OrderCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier_id: UUID
    items: Annotated[list[OrderLineIn], Field(min_length=1, max_length=200)]
    comment: Annotated[str, Field(max_length=2000)] = ""
    delivery_kind: Literal["pickup", "courier", "transport"] = "courier"


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Annotated[str, Field(min_length=1, max_length=32)]


class OpenSaleLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: Annotated[str, Field(max_length=120)] = ""
    name: Annotated[str, Field(min_length=1, max_length=300)]
    quantity: Annotated[int, Field(ge=1, le=9999)]
    price: Annotated[Decimal, Field(ge=0)]
    cost: Annotated[Decimal, Field(ge=0)] = Decimal("0")


class SaleCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external_id: Annotated[str, Field(min_length=1, max_length=120)]
    at: datetime | None = None
    channel: SaleChannel = SaleChannel.API
    customer: Annotated[str, Field(max_length=200)] = ""
    items: Annotated[list[OpenSaleLineIn], Field(min_length=1, max_length=100)]
    status: SaleStatus = SaleStatus.PAID


def _order_out(facts: OpenOrder) -> OpenOrderOut:
    return OpenOrderOut(
        id=facts.id,
        number=facts.number,
        store_id=facts.store_id,
        supplier_id=facts.supplier_id,
        status=facts.status,
        total=facts.total,
        currency=facts.currency,
        created_at=facts.created_at,
        updated_at=facts.updated_at,
    )


def _sale_out(facts: OpenSale) -> OpenSaleOut:
    return OpenSaleOut(
        id=facts.id,
        number=facts.number,
        store_id=facts.store_id,
        channel=facts.channel,
        status=facts.status,
        total=facts.total,
        occurred_at=facts.occurred_at,
    )


def build_open_price_writes(
    guard: OpenGuard,
    ports: PortDirectory,
) -> APIRouter:
    """A supplier's price and stock updates."""
    router = APIRouter(prefix="/v1/open", tags=["open-api"], route_class=logged_route(guard.logs))
    prices_key = Annotated[ApiKeyPrincipal, Depends(require_scope(guard, ApiScope.PRICES_WRITE))]
    stock_key = Annotated[ApiKeyPrincipal, Depends(require_scope(guard, ApiScope.STOCK_WRITE))]

    @router.put("/prices/{sku}")
    async def set_price(key: prices_key, sku: str, body: PriceIn) -> PriceOut:
        if key.kind.value != "supplier":
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        item = await ports.get(OPEN_CATALOG).set_price(key.home, key.account_id, sku, body.price)
        return PriceOut(
            sku=item.sku,
            price=item.price,
            supplier_id=item.supplier_id,
            updated_at=item.updated_at,
        )

    @router.put("/stock/{sku}")
    async def set_stock(key: stock_key, sku: str, body: StockIn) -> StockOut:
        if key.kind.value != "supplier":
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        item = await ports.get(OPEN_CATALOG).set_stock(key.home, key.account_id, sku, body.stock)
        return StockOut(sku=item.sku, stock=item.stock, updated_at=item.updated_at)

    return router


def build_open_order_writes(
    guard: OpenGuard,
    ports: PortDirectory,
    transactions: HomeTransactions,
) -> APIRouter:
    """Creating and moving an order from a key."""
    router = APIRouter(prefix="/v1/open", tags=["open-api"], route_class=logged_route(guard.logs))
    orders_key = Annotated[ApiKeyPrincipal, Depends(require_scope(guard, ApiScope.ORDERS_WRITE))]
    idempotency = OpenIdempotency(transactions)

    @router.post("/orders", status_code=HTTPStatus.CREATED, response_model=OpenOrderOut)
    async def create_order(
        key: orders_key,
        body: OrderCreateIn,
        idempotency_key: IdempotencyKeyHeader,
    ) -> OpenOrderOut | JSONResponse:
        if key.kind.value != "store":
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        path = "/v1/open/orders"
        request_hash = fingerprint_of(body)
        stored = await idempotency.get(
            key.home, key.account_id, idempotency_key, path, request_hash
        )
        if stored is not None:
            return JSONResponse(status_code=stored.status, content=stored.body)
        resolved = await ports.get(OPEN_CATALOG).skus(
            key.home, body.supplier_id, tuple(item.sku for item in body.items)
        )
        lines = []
        for item in body.items:
            found = resolved.get(item.sku)
            if found is None:
                raise AppError(
                    "product_not_found",
                    HTTPStatus.NOT_FOUND,
                    params={"sku": item.sku},
                )
            lines.append(OpenOrderLine(found.product_id, item.quantity))
        order = await ports.get(OPEN_ORDERS).create(
            key.home,
            key.account_id,
            OpenOrderDraft(
                key.created_by,
                body.supplier_id,
                tuple(lines),
                body.comment,
                body.delivery_kind,
                idempotency_key,
                request_hash,
            ),
        )
        answer = _order_out(order).model_dump(mode="json")
        await idempotency.put(
            key.home,
            IdempotentWrite(
                key.account_id,
                idempotency_key,
                path,
                HTTPStatus.CREATED,
                answer,
                request_hash,
            ),
        )
        return JSONResponse(status_code=HTTPStatus.CREATED, content=answer)

    @router.patch("/orders/{order_id}")
    async def change_order(key: orders_key, order_id: UUID, body: StatusIn) -> OpenOrderOut:
        order = await ports.get(OPEN_ORDERS).transition(
            key.home,
            key.account_id,
            key.kind.value,
            key.created_by,
            OpenOrderChange(order_id, body.status),
        )
        return _order_out(order)

    return router


def build_open_sale_writes(guard: OpenGuard, ports: PortDirectory) -> APIRouter:
    """A store's sale ingestion."""
    router = APIRouter(prefix="/v1/open", tags=["open-api"], route_class=logged_route(guard.logs))
    sales_key = Annotated[ApiKeyPrincipal, Depends(require_scope(guard, ApiScope.SALES_WRITE))]

    @router.post("/sales", status_code=HTTPStatus.CREATED)
    async def record_sale(
        key: sales_key,
        body: SaleCreateIn,
        idempotency_key: IdempotencyKeyHeader,
    ) -> OpenSaleOut:
        if key.kind.value != "store":
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        sale = await ports.get(OPEN_SALES).record(
            key.home,
            key.account_id,
            SaleDraft(
                external_id=body.external_id,
                channel=body.channel,
                status=body.status,
                customer=body.customer,
                lines=tuple(
                    SaleLine(item.sku, item.name, item.quantity, item.price, item.cost)
                    for item in body.items
                ),
                occurred_at=body.at,
            ),
            idempotency_key,
        )
        return _sale_out(sale)

    return router
