"""Sending a draft, splitting it and reserving stock (G2.3)."""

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
from gorbusha.features.catalog.application.market_stock import MarketStockService
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, MarketListing
from gorbusha.features.orders.application.drafts import AddLine, Drafts
from gorbusha.features.orders.application.orders import OrdersView
from gorbusha.features.orders.application.send import DraftSender, OrderOrigin
from gorbusha.features.orders.contracts.events import ORDERS_EVENTS
from gorbusha.features.orders.domain.orders import OrderSource
from gorbusha.features.orders.infrastructure.records import (
    Order,
    OrderDraft,
    OrderReservation,
)
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATAR_URLS, PUBLIC_ACCOUNTS
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.features.orders.fakes import NoAvatars
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

SUPPLIER_NAMES = ("Поставщик А", "Поставщик Б")


async def seed(
    homes: DatabaseAccess,
) -> tuple[uuid.UUID, uuid.UUID, list[tuple[uuid.UUID, uuid.UUID]]]:
    store_user, store = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, store_user, store)) as session:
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
    offers: list[tuple[uuid.UUID, uuid.UUID]] = []
    for name in SUPPLIER_NAMES:
        supplier_user, supplier, product = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        async with homes.transactions.begin(
            TenancyScope(Home.RU, supplier_user, supplier)
        ) as session:
            session.add(
                Organization(
                    id=supplier,
                    slug=f"supplier-{supplier.hex[:8]}",
                    name=name,
                    kind="supplier",
                    created_by=supplier_user,
                    city="Москва",
                    contact_name=name,
                    phone="+7 900 000-00-00",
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
                    key=f"{name}|phone",
                    name="Phone",
                    brand="Acme",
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
                    name="Phone",
                    brand="Acme",
                    purchase_price=Decimal("1000"),
                    sale_price=Decimal("1200"),
                    stock=5,
                    sku="A-1",
                    category="phones",
                )
            )
        offers.append((supplier, product))
    return store, store_user, offers


def services(homes: DatabaseAccess) -> tuple[Drafts, DraftSender, OrdersView]:
    directory = PortDirectory()
    directory.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            PUBLIC_ACCOUNTS.bind(AccountDirectory()),
            ACCOUNT_AVATAR_URLS.bind(NoAvatars()),
            MARKET_STOCK.bind(MarketStockService(homes.transactions, directory)),
        ]
    )
    outbox = EventOutbox(EventTypes(ORDERS_EVENTS))
    return (
        Drafts(homes.transactions, directory),
        DraftSender(homes.transactions, directory, outbox),
        OrdersView(homes.transactions, directory, outbox),
    )


async def test_a_mixed_draft_splits_into_one_order_per_supplier_and_a_repeat_returns_it(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, offers = await seed(homes)
    drafts, sender, _ = services(homes)
    draft = await drafts.create(Home.RU, store, user)
    lines = [
        AddLine(supplier, product, index + 1) for index, (supplier, product) in enumerate(offers)
    ]
    added = await drafts.add_items(Home.RU, store, draft.id, lines)

    sent = await sender.send(Home.RU, store, user, added.id)
    again = await sender.send(Home.RU, store, user, added.id)

    assert len(sent) == 2
    assert {order.number for order in sent} != set()
    assert {order.source for order in sent} == {OrderSource.CABINET.value}
    assert [order.id for order in again] == [order.id for order in sent]
    assert {order.supplier_name for order in sent} == set(SUPPLIER_NAMES)
    assert [order.items[0].quantity for order in sent] == [1, 2]
    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, store), read_only=True
    ) as session:
        counts = (
            len(list(await session.scalars(sa.select(Order)))),
            len(list(await session.scalars(sa.select(OrderReservation)))),
        )
        draft_row = await session.get(OrderDraft, draft.id)
    assert counts == (2, 2)
    assert draft_row is not None
    assert draft_row.status == "split"
    events = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT event_type, payload FROM outbox_messages WHERE event_type = %s",
        ("orders.order.created",),
    )
    assert len(events) == 2


async def test_an_api_send_marks_the_order_source(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    store, user, offers = await seed(homes)
    drafts, sender, _ = services(homes)
    draft = await drafts.create(Home.RU, store, user)
    supplier, product = offers[0]
    added = await drafts.add_items(Home.RU, store, draft.id, [AddLine(supplier, product, 1)])

    sent = await sender.send(Home.RU, store, user, added.id, OrderOrigin(source=OrderSource.API))

    assert [order.source for order in sent] == [OrderSource.API.value]


async def test_a_changed_price_refuses_the_send_and_reopens_the_draft(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, offers = await seed(homes)
    drafts, sender, _ = services(homes)
    supplier, product = offers[0]
    draft = await drafts.create(Home.RU, store, user)
    added = await drafts.add_items(Home.RU, store, draft.id, [AddLine(supplier, product, 1)])
    async with homes.transactions.begin(TenancyScope(Home.RU, org_id=supplier)) as session:
        listing = await session.scalar(
            sa.select(MarketListing).where(MarketListing.product_id == product)
        )
        assert listing is not None
        listing.sale_price = Decimal("1300")

    with pytest.raises(AppError) as raised:
        await sender.send(Home.RU, store, user, added.id)

    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, store), read_only=True
    ) as session:
        draft_row = await session.get(OrderDraft, draft.id)
        reservations = list(await session.scalars(sa.select(OrderReservation)))
    assert raised.value.code == "price_changed"
    assert draft_row is not None
    assert draft_row.status == "open"
    assert reservations == []


async def test_insufficient_stock_refuses_the_send(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, offers = await seed(homes)
    drafts, sender, _ = services(homes)
    supplier, product = offers[0]
    async with homes.transactions.begin(TenancyScope(Home.RU, org_id=supplier)) as session:
        listing = await session.scalar(
            sa.select(MarketListing).where(MarketListing.product_id == product)
        )
        assert listing is not None
        listing.stock = 1
    draft = await drafts.create(Home.RU, store, user)
    added = await drafts.add_items(Home.RU, store, draft.id, [AddLine(supplier, product, 2)])

    with pytest.raises(AppError) as raised:
        await sender.send(Home.RU, store, user, added.id)

    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, store), read_only=True
    ) as session:
        draft_row = await session.get(OrderDraft, draft.id)
    assert raised.value.code == "stock_unavailable"
    assert draft_row is not None
    assert draft_row.status == "open"
