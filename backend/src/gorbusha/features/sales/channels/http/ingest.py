"""Open sale ingestion (`/v1/open/sales`, G3.3) and its Telegram bridge (G3.4)."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.sales.application.ingest import SalesIngest
from gorbusha.features.sales.channels.http.access import SalesAccess, require_store
from gorbusha.features.sales.channels.http.sales import SaleOut, sale_out
from gorbusha.features.sales.domain.sales import (
    SaleChannel,
    SaleDraft,
    SaleLine,
    SaleStatus,
)


class SaleLineIn(BaseModel):
    """One incoming sale line."""

    model_config = ConfigDict(extra="forbid")

    sku: Annotated[str, Field(max_length=120)] = ""
    name: Annotated[str, Field(min_length=1, max_length=300)]
    quantity: Annotated[int, Field(ge=1, le=9999)]
    price: Annotated[Decimal, Field(ge=0)]
    cost: Annotated[Decimal, Field(ge=0)]


class OpenSaleIn(BaseModel):
    """A sale from a store's external channel."""

    model_config = ConfigDict(extra="forbid")

    external_id: Annotated[str, Field(min_length=1, max_length=120)]
    channel: SaleChannel
    status: SaleStatus
    customer: Annotated[str, Field(max_length=200)] = ""
    bot_username: Annotated[str | None, Field(max_length=64)] = None
    manager: Annotated[str | None, Field(max_length=120)] = None
    occurred_at: datetime | None = None
    items: Annotated[list[SaleLineIn], Field(min_length=1, max_length=100)]


class TelegramSaleIn(BaseModel):
    """The bot's sale command; the channel is always `telegram`."""

    model_config = ConfigDict(extra="forbid")

    external_id: Annotated[str, Field(min_length=1, max_length=120)]
    status: SaleStatus = SaleStatus.PAID
    customer: Annotated[str, Field(max_length=200)] = ""
    bot_username: Annotated[str, Field(min_length=1, max_length=64)]
    manager: Annotated[str | None, Field(max_length=120)] = None
    occurred_at: datetime | None = None
    items: Annotated[list[SaleLineIn], Field(min_length=1, max_length=100)]


def draft_of(body: OpenSaleIn | TelegramSaleIn, channel: SaleChannel) -> SaleDraft:
    return SaleDraft(
        external_id=body.external_id.strip(),
        channel=channel,
        status=body.status,
        customer=body.customer,
        lines=tuple(
            SaleLine(item.sku, item.name, item.quantity, item.price, item.cost)
            for item in body.items
        ),
        bot_username=body.bot_username,
        manager=body.manager,
        occurred_at=body.occurred_at,
    )


def build_ingest_router(
    ingest: SalesIngest, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The write side of the store's sales channels."""
    router = APIRouter(prefix="/v1/open", tags=["sales"])
    dependency = require_store(transactions, ports)

    @router.post("/sales")
    async def record_sale(
        body: OpenSaleIn,
        idempotency_key: Annotated[
            str, Header(alias="Idempotency-Key", min_length=1, max_length=128)
        ],
        access: Annotated[SalesAccess, Depends(dependency)],
    ) -> SaleOut:
        """Record a sale; the same key and payload returns the same row."""
        found = await ingest.record(
            access.home, access.account_id, draft_of(body, body.channel), idempotency_key
        )
        return sale_out(found.sale)

    @router.post("/sales/telegram")
    async def record_telegram_sale(
        body: TelegramSaleIn,
        idempotency_key: Annotated[
            str, Header(alias="Idempotency-Key", min_length=1, max_length=128)
        ],
        access: Annotated[SalesAccess, Depends(dependency)],
    ) -> SaleOut:
        """The account bot's sale command: the same ingest with the bot username."""
        found = await ingest.record(
            access.home,
            access.account_id,
            draft_of(body, SaleChannel.TELEGRAM),
            idempotency_key,
        )
        return sale_out(found.sale)

    return router
