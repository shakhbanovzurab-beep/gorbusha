"""The revision that repairs stock, reservations, drafts and aliases (audit, 2026-12-22)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from importlib import import_module

import sqlalchemy as sa

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.domain.imports import ParseResult
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogAlias, ProductOffer
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.infrastructure.records import OrderDraft
from tests.features.catalog.test_import_writer import importer, row, seed_list
from tests.features.orders.test_send import seed, services
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

REPAIR = import_module("gorbusha.migrations.versions.2026_12_22_c4e8f1a6b2d9_trade_integrity")
STATEMENTS = ("OFFER_STOCK", "RESERVED_STOCK", "STUCK_DRAFTS", "GUESSED_ALIASES")


async def repair(slot: RunSlot) -> None:
    """Run the revision twice: a repeat must change nothing."""
    for name in STATEMENTS * 2:
        await slot.claimed.connection.execute(getattr(REPAIR, name))


async def test_offers_give_up_the_units_already_delivered(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    org = uuid.uuid4()
    writer = importer(db)
    for name, price, stock in (("Cheap", "1000", 2), ("Middle", "1100", 4), ("Dear", "1200", 6)):
        _, _, price_id = await seed_list(db, org, vendor_name=name)
        await writer._write(org, price_id, ParseResult((row("Phone", price, stock=stock),), ()))
    async with db.transactions.begin(TenancyScope(org_id=org)) as session:
        await session.execute(
            sa.update(MarketListing).where(MarketListing.org_id == org).values(stock=7)
        )
        await session.execute(
            sa.update(CatalogAlias).where(CatalogAlias.org_id == org).values(method="fuzzy")
        )

    await repair(run_slot)

    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        left = await session.scalars(
            sa.select(ProductOffer.stock)
            .where(ProductOffer.org_id == org)
            .order_by(ProductOffer.price)
        )
        assert list(left) == [0, 1, 6]
        assert list(await session.scalars(sa.select(CatalogAlias.id))) == []


async def test_reservations_match_the_orders_and_a_stuck_draft_opens(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, offers = await seed(db)
    (leaked, _), (held, product) = offers
    drafts, sender, _ = services(db)
    sent = await drafts.create(store, user)
    await drafts.add_items(store, sent.id, [AddLine(held, product, 3)])
    await sender.send(store, user, sent.id)
    long_ago = datetime.now(UTC) - timedelta(hours=1)
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        for age in (0, 1):
            session.add(
                OrderDraft(
                    id=uuid.uuid4(), org_id=store, user_id=user, status="sending",
                    comment=f"stuck {age}", updated_at=long_ago - timedelta(hours=age),
                )
            )  # fmt: skip
    for supplier, wrong in ((leaked, 4), (held, 0)):
        async with db.transactions.begin(TenancyScope(org_id=supplier)) as session:
            await session.execute(
                sa.update(MarketListing)
                .where(MarketListing.org_id == supplier)
                .values(reserved_stock=wrong, sale_price=Decimal("1200"))
            )

    await repair(run_slot)

    reserved = []
    for supplier in (leaked, held):
        async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
            reserved.append(
                await session.scalar(
                    sa.select(MarketListing.reserved_stock).where(MarketListing.org_id == supplier)
                )
            )
    async with db.transactions.begin(TenancyScope(user, store), read_only=True) as session:
        opened = await session.scalars(
            sa.select(OrderDraft.comment).where(OrderDraft.status == "open")
        )
        assert list(opened) == ["stuck 0"]
    assert reserved == [0, 3]
