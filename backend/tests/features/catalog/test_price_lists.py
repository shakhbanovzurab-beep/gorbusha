"""Creating, replacing and reading a price list through the service (G1.2)."""

import uuid
from decimal import Decimal

import pytest
import sqlalchemy as sa

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.price_lists import PriceListDraft, PriceLists
from gorbusha.features.catalog.application.tasks import ParsePriceListPayload
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult, PriceListKind
from gorbusha.features.catalog.infrastructure.records import (
    MarketListing,
    PriceList,
    PriceListImport,
    ProductOffer,
    Vendor,
)
from gorbusha.features.files.contracts import UPLOADS, ClaimedObject
from gorbusha.features.files.domain.purposes import UploadPurpose
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


class Uploads:
    """A ready upload of the purpose; every claim answers the same object."""

    def __init__(self, upload_id: uuid.UUID) -> None:
        self.upload_id = upload_id
        self.calls: list[tuple[uuid.UUID, UploadPurpose]] = []

    async def claim(
        self, session: object, upload_id: uuid.UUID, purpose: UploadPurpose
    ) -> ClaimedObject:
        del session
        self.calls.append((upload_id, purpose))
        return ClaimedObject(
            upload_id=upload_id,
            object_key=f"transient/{upload_id}.csv",
            size_bytes=1024,
            content_type="text/csv",
            filename="price.csv",
        )


class Tasks:
    """Records the parse task instead of queueing it."""

    def __init__(self) -> None:
        self.sent: list[tuple[TaskDeclaration[TaskPayload], TaskPayload]] = []

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        self.sent.append((task, payload))
        return "task-1"


async def seed_vendor(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    user, org, vendor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(Vendor(id=vendor, org_id=org, name="Acme", normalized_name="acme"))
    return user, org, vendor


def service(homes: DatabaseAccess, tasks: Tasks, uploads: Uploads) -> PriceLists:
    ports = PortDirectory()
    ports.install([UPLOADS.bind(uploads)])
    return PriceLists(homes.transactions, ports, tasks)


async def test_a_price_list_is_created_and_its_parse_queued(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org, vendor = await seed_vendor(homes)
    upload = uuid.uuid4()
    tasks = Tasks()
    price_lists = service(homes, tasks, Uploads(upload))

    facts = await price_lists.create(
        Home.RU, org, user, PriceListDraft(vendor, PriceListKind.PRICE, upload, "November")
    )

    assert (facts.vendor_name, facts.kind, facts.status, facts.items_count) == (
        "Acme",
        "price",
        "processing",
        0,
    )
    [task] = tasks.sent
    assert task[0].name == "catalog.parse_price_list"
    payload = task[1]
    assert isinstance(payload, ParsePriceListPayload)
    assert (payload.home, payload.org_id, payload.price_list_id) == (Home.RU, org, facts.id)
    assert payload.file_key.startswith("transient/")
    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        record = await session.get(PriceList, facts.id)
        run = await session.scalar(
            sa.select(PriceListImport).where(PriceListImport.price_list_id == facts.id)
        )
    assert record is not None
    assert (record.file_name, record.file_size, record.comment) == (
        "price.csv",
        1024,
        "November",
    )
    assert run is not None
    assert run.status == "processing"


async def test_a_replacement_keeps_the_list_and_queues_again(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org, vendor = await seed_vendor(homes)
    tasks = Tasks()
    price_lists = service(homes, tasks, Uploads(uuid.uuid4()))
    created = await price_lists.create(
        Home.RU, org, user, PriceListDraft(vendor, PriceListKind.PRICE, uuid.uuid4())
    )

    replaced = await price_lists.replace(Home.RU, org, user, created.id, uuid.uuid4())

    assert replaced.id == created.id
    assert replaced.status == "processing"
    assert len(tasks.sent) == 2


async def test_an_unknown_vendor_is_not_found(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, org, _ = await seed_vendor(homes)
    price_lists = service(homes, Tasks(), Uploads(uuid.uuid4()))

    with pytest.raises(AppError) as raised:
        await price_lists.create(
            Home.RU, org, user, PriceListDraft(uuid.uuid4(), PriceListKind.PRICE, uuid.uuid4())
        )

    assert raised.value.code == "vendor_not_found"


async def test_a_refresh_parses_the_stored_file_again(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org, vendor = await seed_vendor(homes)
    tasks = Tasks()
    price_lists = service(homes, tasks, Uploads(uuid.uuid4()))
    created = await price_lists.create(
        Home.RU, org, user, PriceListDraft(vendor, PriceListKind.PRICE, uuid.uuid4())
    )
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        record = await session.get(PriceList, created.id)
        assert record is not None
        record.status = "ready"
        record.items_count = 3
        record.error_code = "no_rows"

    refreshed = await price_lists.refresh(Home.RU, org, user, created.id)

    assert (refreshed.status, refreshed.items_count, refreshed.error_code) == (
        "processing",
        0,
        None,
    )
    assert len(tasks.sent) == 2
    first, second = tasks.sent[0][1], tasks.sent[1][1]
    assert isinstance(first, ParsePriceListPayload)
    assert isinstance(second, ParsePriceListPayload)
    assert second.file_key == first.file_key


async def test_a_running_import_cannot_be_refreshed(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org, vendor = await seed_vendor(homes)
    price_lists = service(homes, Tasks(), Uploads(uuid.uuid4()))
    created = await price_lists.create(
        Home.RU, org, user, PriceListDraft(vendor, PriceListKind.PRICE, uuid.uuid4())
    )

    with pytest.raises(AppError) as raised:
        await price_lists.refresh(Home.RU, org, user, created.id)

    assert raised.value.code == "price_list_processing"


async def test_a_list_and_its_offers_move_to_another_supplier(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org, first = await seed_vendor(homes)
    second = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(Vendor(id=second, org_id=org, name="Beta", normalized_name="beta"))
    tasks = Tasks()
    price_lists = service(homes, tasks, Uploads(uuid.uuid4()))
    created = await price_lists.create(
        Home.RU, org, user, PriceListDraft(first, PriceListKind.PRICE, uuid.uuid4())
    )
    await PriceListImporter(
        homes.transactions, {}, EventOutbox(EventTypes([PriceListUpdated, PriceChanged]))
    )._write(
        Home.RU,
        org,
        created.id,
        ParseResult(
            (
                ParsedRow(
                    row=2,
                    name="iPhone 15",
                    brand="Apple",
                    sku="A-1",
                    price=Decimal("1000"),
                    stock=5,
                    currency="RUB",
                    storage=None,
                    place=None,
                ),
            ),
            (),
        ),
    )

    moved = await price_lists.reassign(Home.RU, org, user, created.id, second)

    assert (moved.vendor_id, moved.vendor_name) == (second, "Beta")
    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        offer = await session.scalar(
            sa.select(ProductOffer).where(ProductOffer.price_list_id == created.id)
        )
        listing = await session.scalar(sa.select(MarketListing).where(MarketListing.org_id == org))
        best = await session.get(ProductOffer, listing.best_offer_id) if listing else None
    assert offer is not None
    assert offer.vendor_id == second
    assert best is not None
    assert best.vendor_id == second


async def test_a_running_list_cannot_move_and_the_target_must_exist(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org, vendor = await seed_vendor(homes)
    price_lists = service(homes, Tasks(), Uploads(uuid.uuid4()))
    created = await price_lists.create(
        Home.RU, org, user, PriceListDraft(vendor, PriceListKind.PRICE, uuid.uuid4())
    )

    with pytest.raises(AppError) as running:
        await price_lists.reassign(Home.RU, org, user, created.id, uuid.uuid4())
    assert running.value.code == "price_list_processing"

    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        record = await session.get(PriceList, created.id)
        assert record is not None
        record.status = "ready"
    with pytest.raises(AppError) as unknown:
        await price_lists.reassign(Home.RU, org, user, created.id, uuid.uuid4())
    assert unknown.value.code == "vendor_not_found"
