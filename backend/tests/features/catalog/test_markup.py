"""Markup rules and overrides, and the listings they rebuild (G1.4)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.events.records import OutboxMessage
from gorbusha.core.events.subscriptions import ReceivedEvent
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.features.catalog.application.catalog_facts import CatalogRowFacts
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.markup import Markup, OverrideValue
from gorbusha.features.catalog.application.markup_rules import MarkupRuleDraft, MarkupRulePatch
from gorbusha.features.catalog.application.recompute import RecomputeListings
from gorbusha.features.catalog.application.tasks import RecomputePayload
from gorbusha.features.catalog.channels.subscriptions import subscriptions
from gorbusha.features.catalog.contracts.events import (
    CATALOG_EVENTS,
    MarkupChanged,
    PriceChanged,
    PriceListUpdated,
)
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.infrastructure.market_records import MarkupOverride
from gorbusha.features.catalog.infrastructure.records import PriceList, PriceListImport, Vendor
from tests.features.catalog.catalog_seats import catalog_outbox
from tests.features.catalog.intake_bench import code_reader
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.support.unused_objects import UNUSED_OBJECTS


class Queue:
    """Records the recompute payloads instead of queueing them; it may refuse."""

    def __init__(self, *, refuses: bool = False) -> None:
        self.sent: list[RecomputePayload] = []
        self.refuses = refuses

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        assert task.name == "catalog.recompute_listings"
        assert isinstance(payload, RecomputePayload)
        if self.refuses:
            raise TaskQueueUnavailableError(task.queue)
        self.sent.append(payload)
        return "task-1"


OUTBOX = EventOutbox(EventTypes(CATALOG_EVENTS))


async def announced(db: DatabaseAccess, org: uuid.UUID) -> list[MarkupChanged]:
    """The markup changes the outbox holds for the account, oldest first."""
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        rows = await session.scalars(
            select(OutboxMessage.payload)
            .where(
                OutboxMessage.org_id == org,
                OutboxMessage.event_type == MarkupChanged.event_type,
            )
            .order_by(OutboxMessage.id)
        )
        return [MarkupChanged.model_validate(row) for row in rows]


async def rebuild_announced(db: DatabaseAccess, org: uuid.UUID) -> RecomputePayload:
    """Deliver the latest markup change the way the consumer does, and run its rebuild."""
    queue = Queue()
    await deliver(db, (await announced(db, org))[-1], queue)
    await RecomputeListings(db.transactions, catalog_outbox()).run(queue.sent[-1])
    return queue.sent[-1]


async def deliver(db: DatabaseAccess, event: MarkupChanged, queue: Queue) -> None:
    [subscription] = subscriptions(queue)
    scope = TenancyScope(org_id=event.org_id)
    received = ReceivedEvent(event, uuid.uuid4(), 1, datetime.now(UTC), scope)
    async with db.transactions.begin(scope) as session:
        await subscription.handle(session, received)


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


async def seed(db: DatabaseAccess) -> uuid.UUID:
    org, user, vendor, price_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, org)) as session:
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
        db.transactions,
        UNUSED_OBJECTS,
        EventOutbox(EventTypes([PriceListUpdated, PriceChanged])),
        code_reader(),
    )
    await importer._write(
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


def service(db: DatabaseAccess) -> Markup:
    return Markup(db.transactions, OUTBOX)


async def test_a_rule_is_saved_and_rebuilds_in_its_task(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    markups = service(db)

    rule = await markups.create_rule(
        org,
        MarkupRuleDraft("category", "phones", "percent", Decimal("10")),
    )

    assert (rule.scope, rule.target, rule.value, rule.active) == (
        "category",
        "phones",
        Decimal("10"),
        True,
    )
    rebuilt = await rebuild_announced(db, org)
    assert (rebuilt.markup_scope, rebuilt.target) == ("category", "phones")
    assert (await row_of(db, org, "Apple|iphone 15")).sale == Decimal("1100")
    assert (await row_of(db, org, "Apple|airpods pro")).sale == Decimal("200")

    toggled = await markups.toggle_rule(org, rule.id)
    assert not toggled.active
    await rebuild_announced(db, org)
    assert (await row_of(db, org, "Apple|iphone 15")).sale == Decimal("1000")


async def test_an_override_beats_the_rule_and_can_be_cleared(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    markups = service(db)
    await markups.create_rule(org, MarkupRuleDraft("category", "phones", "percent", Decimal("10")))
    await rebuild_announced(db, org)

    await markups.override(org, "Apple|iphone 15", OverrideValue("fixed", Decimal("500")))
    assert (await row_of(db, org, "Apple|iphone 15")).sale == Decimal("1500")

    await markups.clear_override(org, "Apple|iphone 15")
    assert (await row_of(db, org, "Apple|iphone 15")).sale == Decimal("1100")


async def test_a_bulk_override_updates_only_the_found_products(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    markups = service(db)

    updated = await markups.bulk_override(
        org,
        ["Apple|iphone 15", "Apple|airpods pro", "missing|product"],
        OverrideValue("fixed", Decimal("100")),
    )

    assert updated == 2
    assert (await row_of(db, org, "Apple|iphone 15")).sale == Decimal("1100")
    assert (await row_of(db, org, "Apple|airpods pro")).sale == Decimal("300")


async def test_clearing_all_overrides_schedules_the_whole_account(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    markups = service(db)
    await markups.bulk_override(org, ["Apple|iphone 15"], OverrideValue("fixed", Decimal("100")))

    await markups.clear_all(org)

    rebuilt = await rebuild_announced(db, org)
    assert (rebuilt.markup_scope, rebuilt.target) == ("all", None)
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        overrides = await session.scalar(select(func.count()).select_from(MarkupOverride))
    assert overrides == 0


async def test_a_saved_rule_reaches_the_listings_after_the_queue_refused(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    """The change commits with its event: a refused queue delays the rebuild, never loses it."""
    del run_slot
    org = await seed(db)
    await service(db).create_rule(
        org, MarkupRuleDraft("product", "Apple|iphone 15", "percent", Decimal("10"))
    )
    [change] = await announced(db, org)

    with pytest.raises(TaskQueueUnavailableError):
        await deliver(db, change, Queue(refuses=True))
    repeated = Queue()
    await deliver(db, change, repeated)
    await RecomputeListings(db.transactions, catalog_outbox()).run(repeated.sent[-1])

    assert (await row_of(db, org, "Apple|iphone 15")).sale == Decimal("1100")
    assert (await row_of(db, org, "Apple|airpods pro")).sale == Decimal("200")


async def test_a_moved_rule_announces_the_old_and_the_new_scope(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org, vendor = await seed(db), uuid.uuid4()
    markups = service(db)
    rule = await markups.create_rule(
        org, MarkupRuleDraft("category", "Моя категория", "percent", Decimal("10"))
    )

    await markups.update_rule(org, rule.id, MarkupRulePatch(scope="vendor", target=str(vendor)))

    created, old, new = await announced(db, org)
    # Название категории — текст человека: в событие он не попадает, пересобирается всё.
    assert (created.markup_scope, created.category) == ("all", None)
    assert old == created
    assert (new.markup_scope, new.vendor_id) == ("vendor", vendor)


async def test_an_unknown_rule_is_not_found(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(db)

    with pytest.raises(AppError) as raised:
        await service(db).toggle_rule(org, uuid.uuid4())

    assert raised.value.code == "markup_rule_not_found"


async def row_of(db: DatabaseAccess, org: uuid.UUID, key: str) -> CatalogRowFacts:
    return await CatalogReads(db.transactions).row(org, key)
