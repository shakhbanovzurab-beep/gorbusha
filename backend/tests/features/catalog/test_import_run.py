"""Running the parse task over a stored object (G1.2)."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast

import sqlalchemy as sa

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import ObjectInfo, ObjectStorage, ObjectStream
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.infrastructure.records import (
    MarketListing,
    PriceList,
    ProductOffer,
    Vendor,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


class Stream:
    """One object's bytes."""

    def __init__(self, data: bytes) -> None:
        self._data = data

    @property
    def info(self) -> ObjectInfo:
        return ObjectInfo(
            key="k",
            size=len(self._data),
            etag="etag",
            last_modified=datetime.now(UTC),
            content_type="text/csv",
        )

    async def chunks(self, size: int) -> AsyncIterator[bytes]:
        del size
        yield self._data


class Storage:
    """A bucket holding one object."""

    def __init__(self, data: bytes) -> None:
        self._data = data

    @asynccontextmanager
    async def open(self, key: str) -> AsyncIterator[ObjectStream]:
        del key
        yield Stream(self._data)


async def seed(homes: DatabaseAccess, filename: str = "price.csv") -> tuple[uuid.UUID, uuid.UUID]:
    org, user, vendor, price_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(Vendor(id=vendor, org_id=org, name="Acme", normalized_name="acme"))
        await session.flush()
        session.add(
            PriceList(
                id=price_id,
                org_id=org,
                vendor_id=vendor,
                kind="price",
                file_name=filename,
                file_key="k",
                file_size=10,
                status="processing",
                uploaded_at=datetime.now(UTC),
            )
        )
    return org, price_id


def importer(homes: DatabaseAccess, data: bytes) -> PriceListImporter:
    return PriceListImporter(
        homes.transactions,
        cast("dict[Home, ObjectStorage]", {Home.RU: Storage(data)}),
        EventOutbox(EventTypes([PriceListUpdated, PriceChanged])),
    )


async def test_the_task_reads_the_object_parses_and_writes(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org, price_id = await seed(homes)
    data = "Наименование;Цена;Остаток\niPhone 15;1000;4\n".encode()

    await importer(homes, data).run(Home.RU, org, price_id, "k")

    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        record = await session.get(PriceList, price_id)
        offer = await session.scalar(sa.select(ProductOffer))
        listing = await session.scalar(sa.select(MarketListing))

    assert record is not None
    assert (record.status, record.items_count) == ("ready", 1)
    assert offer is not None
    assert (offer.price, offer.stock) == (Decimal("1000"), 4)
    assert listing is not None
    assert listing.sale_price == Decimal("1000")


async def test_an_unreadable_file_marks_the_list_failed(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org, price_id = await seed(homes, filename="price.pdf")

    await importer(homes, b"%PDF").run(Home.RU, org, price_id, "k")

    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        record = await session.get(PriceList, price_id)
        offers = list(await session.scalars(sa.select(ProductOffer)))

    assert record is not None
    assert (record.status, record.error_code) == ("failed", "unsupported_file")
    assert offers == []
