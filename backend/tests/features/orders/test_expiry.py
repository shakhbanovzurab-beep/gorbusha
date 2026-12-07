"""A stale sent order releases its reservation (G2.6)."""

from datetime import UTC, datetime, timedelta

import sqlalchemy as sa

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.market_stock import MarketStockService
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.catalog.infrastructure.records import MarketListing
from gorbusha.features.orders.application.drafts import AddLine, Drafts
from gorbusha.features.orders.application.expiry import ExpireReservations
from gorbusha.features.orders.application.send import DraftSender
from gorbusha.features.orders.contracts.events import ORDERS_EVENTS
from gorbusha.features.orders.infrastructure.records import (
    Order,
    OrderReservation,
)
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATAR_URLS, PUBLIC_ACCOUNTS
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.fakes import NoAvatars
from tests.features.orders.test_send import seed
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_urls,
)
from tests.harness.run_slot import RunSlot


async def test_a_stale_sent_order_is_cancelled_and_its_stock_returned(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, offers = await seed(homes)
    supplier, product = offers[0]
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
    drafts = Drafts(homes.transactions, directory)
    sender = DraftSender(homes.transactions, directory, outbox)
    draft = await drafts.create(Home.RU, store, user)
    added = await drafts.add_items(Home.RU, store, draft.id, [AddLine(supplier, product, 2)])
    [order] = await sender.send(Home.RU, store, user, added.id)

    async with homes.transactions.begin(TenancyScope(Home.RU, user, store)) as session:
        row = await session.get(Order, order.id, with_for_update=True)
        assert row is not None
        row.created_at = datetime.now(UTC) - timedelta(days=8)

    async with open_database_access(
        slot_urls(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as workers:
        await workers.gate.verify_at_start()
        expiry = ExpireReservations(workers.transactions, directory, outbox)
        assert await expiry.run(Home.RU) == 1

    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, store), read_only=True
    ) as session:
        row = await session.get(Order, order.id)
        [reservation] = list(await session.scalars(sa.select(OrderReservation)))
        assert row is not None
        assert row.status == "cancelled"
        assert reservation.state == "released"
    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=supplier), read_only=True
    ) as session:
        listing = await session.scalar(sa.select(MarketListing))
        assert listing is not None
        assert (listing.stock, listing.reserved_stock) == (5, 0)
