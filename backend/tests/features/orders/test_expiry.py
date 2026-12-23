"""A stale sent order releases its reservation (G2.6)."""

from datetime import UTC, datetime, timedelta

import sqlalchemy as sa

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.market_stock import MarketStockService
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.orders.application.drafts import AddLine, Drafts
from gorbusha.features.orders.application.expiry import ExpireReservations
from gorbusha.features.orders.application.send import DraftSender
from gorbusha.features.orders.contracts.events import ORDERS_EVENTS
from gorbusha.features.orders.infrastructure.records import Order, OrderReservation
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATAR_URLS, PUBLIC_ACCOUNTS
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.fakes import NoAvatars
from tests.features.orders.test_send import seed
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot


async def test_a_stale_sent_order_is_cancelled_and_its_stock_returned(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, offers = await seed(db)
    supplier, product = offers[0]
    directory = PortDirectory()
    directory.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            PUBLIC_ACCOUNTS.bind(AccountDirectory()),
            ACCOUNT_AVATAR_URLS.bind(NoAvatars()),
            MARKET_STOCK.bind(MarketStockService(db.transactions, directory)),
        ]
    )
    outbox = EventOutbox(EventTypes(ORDERS_EVENTS))
    drafts = Drafts(db.transactions, directory)
    sender = DraftSender(db.transactions, directory, outbox)
    draft = await drafts.create(store, user)
    added = await drafts.add_items(store, draft.id, [AddLine(supplier, product, 2)])
    [order] = await sender.send(store, user, added.id)

    async with db.transactions.begin(TenancyScope(user, store)) as session:
        row = await session.get(Order, order.id, with_for_update=True)
        assert row is not None
        row.created_at = datetime.now(UTC) - timedelta(days=8)

    async with open_database_access(
        slot_url(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as workers:
        await workers.gate.verify_at_start()
        expiry = ExpireReservations(workers.transactions, directory, outbox)
        assert await expiry.run() == 1

    async with db.transactions.begin(TenancyScope(user, store), read_only=True) as session:
        row = await session.get(Order, order.id)
        [reservation] = list(await session.scalars(sa.select(OrderReservation)))
        assert row is not None
        assert row.status == "cancelled"
        assert reservation.state == "released"
    async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
        listing = await session.scalar(sa.select(MarketListing))
        assert listing is not None
        assert (listing.stock, listing.reserved_stock) == (5, 0)
