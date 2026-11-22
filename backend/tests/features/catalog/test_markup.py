"""Markup rules and overrides, and the listings they rebuild (G1.4)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.features.catalog.application.catalog_reads import CatalogReads, CatalogRowFacts
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.markup import (
    Markup,
    MarkupRuleDraft,
    OverrideValue,
)
from gorbusha.features.catalog.application.recompute import RecomputeListings
from gorbusha.features.catalog.application.tasks import RecomputePayload
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.infrastructure.records import (
    MarkupOverride,
    PriceList,
    PriceListImport,
    Vendor,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


class Tasks:
    """Records the recompute payloads instead of queueing them."""

    def __init__(self) -> None:
        self.sent: list[RecomputePayload] = []

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        assert task.name == "catalog.recompute_listings"
        assert isinstance(payload, RecomputePayload)
        self.sent.append(payload)
        return "task-1"


def row(name: str, brand: str, price: str, sku: str, stock: int = 5) -> ParsedRow:
    return ParsedRow(
        row=2,
        name=name,
        brand=brand,
        sku=sku,
        price=Decimal(price),
        stock=stock,
        currency="RUB",
        storage=None,
        place=None,
    )


async def seed(homes: DatabaseAccess) -> uuid.UUID:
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
                file_name="price.csv",
                file_key="k",
                file_size=10,
                status="processing",
                uploaded_at=datetime.now(UTC),
            )
        )
        session.add(
            PriceListImport(
                id=uuid.uuid4(), org_id=org, price_list_id=price_id, status="processing"
            )
        )
    importer = PriceListImporter(
        homes.transactions, {}, EventOutbox(EventTypes([PriceListUpdated, PriceChanged]))
    )
    await importer._write(
        Home.RU,
        org,
        price_id,
        ParseResult(
            (
                row("iPhone 15", "Apple", "1000", "IPHONE"),
                row("AirPods Pro", "Apple", "200", "AIRPODS"),
            ),
            (),
        ),
    )
    return org


def service(homes: DatabaseAccess, tasks: Tasks) -> Markup:
    return Markup(homes.transactions, tasks)


async def test_a_rule_is_saved_and_rebuilds_in_its_task(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(homes)
    tasks = Tasks()
    markups = service(homes, tasks)

    rule = await markups.create_rule(
        Home.RU,
        org,
        MarkupRuleDraft("category", "phones", "percent", Decimal("10")),
    )

    assert (rule.scope, rule.target, rule.value, rule.active) == (
        "category",
        "phones",
        Decimal("10"),
        True,
    )
    assert tasks.sent[-1].markup_scope == "category"
    assert tasks.sent[-1].target == "phones"
    await RecomputeListings(homes.transactions).run(tasks.sent[-1])
    assert (await row_of(homes, org, "Apple|iphone 15")).sale == Decimal("1100")
    assert (await row_of(homes, org, "Apple|airpods pro")).sale == Decimal("200")

    toggled = await markups.toggle_rule(Home.RU, org, rule.id)
    assert not toggled.active
    await RecomputeListings(homes.transactions).run(tasks.sent[-1])
    assert (await row_of(homes, org, "Apple|iphone 15")).sale == Decimal("1000")


async def test_an_override_beats_the_rule_and_can_be_cleared(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(homes)
    tasks = Tasks()
    markups = service(homes, tasks)
    await markups.create_rule(
        Home.RU, org, MarkupRuleDraft("category", "phones", "percent", Decimal("10"))
    )
    await RecomputeListings(homes.transactions).run(tasks.sent[-1])

    await markups.override(Home.RU, org, "Apple|iphone 15", OverrideValue("fixed", Decimal("500")))
    assert (await row_of(homes, org, "Apple|iphone 15")).sale == Decimal("1500")

    await markups.clear_override(Home.RU, org, "Apple|iphone 15")
    assert (await row_of(homes, org, "Apple|iphone 15")).sale == Decimal("1100")


async def test_a_bulk_override_updates_only_the_found_products(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(homes)
    markups = service(homes, Tasks())

    updated = await markups.bulk_override(
        Home.RU,
        org,
        ["Apple|iphone 15", "Apple|airpods pro", "missing|product"],
        OverrideValue("fixed", Decimal("100")),
    )

    assert updated == 2
    assert (await row_of(homes, org, "Apple|iphone 15")).sale == Decimal("1100")
    assert (await row_of(homes, org, "Apple|airpods pro")).sale == Decimal("300")


async def test_clearing_all_overrides_schedules_the_whole_account(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(homes)
    tasks = Tasks()
    markups = service(homes, tasks)
    await markups.bulk_override(
        Home.RU, org, ["Apple|iphone 15"], OverrideValue("fixed", Decimal("100"))
    )

    await markups.clear_all(Home.RU, org)

    assert tasks.sent[-1].markup_scope == "all"
    assert tasks.sent[-1].target is None
    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        overrides = await session.scalar(select(func.count()).select_from(MarkupOverride))
    assert overrides == 0


async def test_an_unknown_rule_is_not_found(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(homes)

    with pytest.raises(AppError) as raised:
        await service(homes, Tasks()).toggle_rule(Home.RU, org, uuid.uuid4())

    assert raised.value.code == "markup_rule_not_found"


async def row_of(homes: DatabaseAccess, org: uuid.UUID, key: str) -> CatalogRowFacts:
    return await CatalogReads(homes.transactions).row(Home.RU, org, key)
