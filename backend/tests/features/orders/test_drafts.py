"""A store's draft through the application service (G2.2)."""

import asyncio
import uuid
from decimal import Decimal

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.market_stock import MarketStockService
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogProduct
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.orders.application.drafts import AddLine, DraftPatch, Drafts
from gorbusha.features.orders.channels.http.access import require_store
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def seed(db: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    store_user, store = uuid.uuid4(), uuid.uuid4()
    supplier_user, supplier, product = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(store_user, store)) as session:
        session.add(
            Organization(
                id=store,
                slug=f"store-{store.hex[:8]}",
                name="Магазин",
                kind="store",
                created_by=store_user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=store,
                user_id=store_user,
                role="owner",
                job_title="head",
            )
        )
    async with db.transactions.begin(TenancyScope(supplier_user, supplier)) as session:
        session.add(
            Organization(
                id=supplier,
                slug=f"supplier-{supplier.hex[:8]}",
                name="Поставщик",
                kind="supplier",
                created_by=supplier_user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=supplier,
                user_id=supplier_user,
                role="owner",
                job_title="head",
            )
        )
        session.add(
            CatalogProduct(
                id=product,
                org_id=supplier,
                key="Apple|iphone 15",
                name="iPhone 15",
                brand="Apple",
                category="phones",
            )
        )
        await session.flush()
        session.add(
            MarketListing(
                id=uuid.uuid4(),
                org_id=supplier,
                product_id=product,
                best_offer_id=uuid.uuid4(),
                name="iPhone 15",
                brand="Apple",
                purchase_price=Decimal("1000"),
                sale_price=Decimal("1200"),
                stock=5,
                sku="A-1",
                category="phones",
            )
        )
    return store, store_user, supplier, supplier_user, product


async def add_listing(
    db: DatabaseAccess, supplier: uuid.UUID, supplier_user: uuid.UUID, suffix: str
) -> uuid.UUID:
    product = uuid.uuid4()
    async with db.transactions.begin(TenancyScope(supplier_user, supplier)) as session:
        session.add(
            CatalogProduct(
                id=product,
                org_id=supplier,
                key=f"Apple|iphone {suffix}",
                name=f"iPhone {suffix}",
                brand="Apple",
                category="phones",
            )
        )
        await session.flush()
        session.add(
            MarketListing(
                id=uuid.uuid4(),
                org_id=supplier,
                product_id=product,
                best_offer_id=uuid.uuid4(),
                name=f"iPhone {suffix}",
                brand="Apple",
                purchase_price=Decimal("1000"),
                sale_price=Decimal("1200"),
                stock=5,
                sku=f"A-{suffix}",
                category="phones",
            )
        )
    return product


def draft_service(db: DatabaseAccess) -> Drafts:
    directory = PortDirectory()
    market = MarketStockService(db.transactions, directory)
    directory.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            MARKET_STOCK.bind(market),
        ]
    )
    return Drafts(db.transactions, directory)


async def test_a_draft_quotes_the_market_and_merges_the_same_line(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, supplier, _, product = await seed(db)
    drafts = draft_service(db)

    created = await drafts.create(store, user)
    first = await drafts.add_items(store, created.id, [AddLine(supplier, product, 2)])
    second = await drafts.add_items(store, created.id, [AddLine(supplier, product, 1)])

    assert len(first.items) == 1
    assert first.items[0].supplier_name == "Поставщик"
    assert first.items[0].price == Decimal("1200")
    assert second.items[0].quantity == 3
    assert second.total == Decimal("3600")


async def test_a_draft_can_change_quantity_and_comment_and_remove_a_line(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, supplier, _, product = await seed(db)
    drafts = draft_service(db)
    created = await drafts.create(store, user)
    added = await drafts.add_items(store, created.id, [AddLine(supplier, product, 1)])

    patched = await drafts.patch(
        store, created.id, DraftPatch(comment="Позвонить", delivery="pickup")
    )
    changed = await drafts.set_quantity(store, created.id, added.items[0].id, 7)
    removed = await drafts.remove_item(store, created.id, added.items[0].id)

    assert (patched.comment, patched.delivery) == ("Позвонить", "pickup")
    assert changed.items[0].quantity == 7
    assert removed.items == ()


async def test_bulk_lines_change_quantity_and_remove_idempotently(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, supplier, supplier_user, first = await seed(db)
    second = await add_listing(db, supplier, supplier_user, "second")
    drafts = draft_service(db)
    created = await drafts.create(store, user)
    added = await drafts.add_items(
        store, created.id, [AddLine(supplier, first, 1), AddLine(supplier, second, 2)]
    )
    ids = [item.id for item in added.items]

    set_qty = await drafts.set_items_quantity(store, created.id, ids, 5)
    assert {item.id: item.quantity for item in set_qty.items} == {ids[0]: 5, ids[1]: 5}
    adjusted = await drafts.adjust_items_quantity(store, created.id, [ids[0], uuid.uuid4()], -2)
    assert {item.id: item.quantity for item in adjusted.items} == {ids[0]: 3, ids[1]: 5}
    clamped = await drafts.adjust_items_quantity(store, created.id, ids, 9998)
    assert {item.quantity for item in clamped.items} == {9999}

    removed = await drafts.remove_items(store, created.id, [ids[0], uuid.uuid4()])
    assert [item.id for item in removed.items] == [ids[1]]
    repeated = await drafts.remove_items(store, created.id, [ids[0]])
    assert [item.id for item in repeated.items] == [ids[1]]


async def test_a_foreign_store_does_not_see_the_draft(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, _, _, _ = await seed(db)
    drafts = draft_service(db)
    created = await drafts.create(store, user)

    with pytest.raises(AppError) as raised:
        await drafts.get(uuid.uuid4(), created.id)

    assert raised.value.code == "draft_not_found"


async def test_a_missing_listing_is_refused(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    store, user, supplier, _, _ = await seed(db)
    drafts = draft_service(db)
    created = await drafts.create(store, user)

    with pytest.raises(AppError) as raised:
        await drafts.add_items(store, created.id, [AddLine(supplier, uuid.uuid4(), 1)])

    assert raised.value.code == "listing_not_found"


async def test_a_supplier_is_refused_by_the_draft_gate(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    _, _, _, supplier_user, _ = await seed(db)
    directory = PortDirectory()
    directory.install([ACCOUNT_READER.bind(AccountDirectory())])

    with pytest.raises(AppError) as raised:
        await require_store(db.transactions, directory)(
            person=Principal(user_id=supplier_user, token_version=1),
            portal_role=None,
        )

    assert raised.value.code == "store_only"


async def test_two_tabs_opening_a_draft_at_once_get_the_same_one(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, *_ = await seed(db)
    drafts = draft_service(db)

    opened = await asyncio.gather(*(drafts.create(store, user) for _ in range(6)))

    assert len({draft.id for draft in opened}) == 1
    assert len(await drafts.list(store)) == 1
