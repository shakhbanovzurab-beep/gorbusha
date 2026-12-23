"""A send that dies midway leaves no stock held and no draft stuck in `sending`."""

import asyncio
import uuid

import pytest
import sqlalchemy as sa

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.application.send import DraftSender
from gorbusha.features.orders.infrastructure.records import Order, OrderDraft
from tests.features.orders.test_send import seed, services
from tests.harness.database_access import DatabaseAccess


class ProcessDiedError(BaseException):
    """What a killed process looks like to the code: nothing after it runs."""


async def reserved(db: DatabaseAccess, supplier: uuid.UUID) -> int:
    async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
        held = await session.scalar(
            sa.select(MarketListing.reserved_stock).where(MarketListing.org_id == supplier)
        )
    assert held is not None
    return held


@pytest.mark.parametrize("failure", [ProcessDiedError, asyncio.CancelledError])
async def test_a_send_cut_after_the_reservation_changes_nothing(
    db: DatabaseAccess, monkeypatch: pytest.MonkeyPatch, failure: type[BaseException]
) -> None:
    store, user, offers = await seed(db)
    drafts, sender, _ = services(db)
    draft = await drafts.create(store, user)
    await drafts.add_items(
        store, draft.id, [AddLine(supplier, product, 2) for supplier, product in offers]
    )

    async def die(*_: object, **__: object) -> None:
        raise failure

    with monkeypatch.context() as patch:
        patch.setattr(DraftSender, "_create", die)
        with pytest.raises(failure):
            await sender.send(store, user, draft.id)

    assert [await reserved(db, supplier) for supplier, _ in offers] == [0, 0]
    async with db.transactions.begin(TenancyScope(user, store), read_only=True) as session:
        stored = await session.get(OrderDraft, draft.id)
        orders = await session.scalar(sa.select(sa.func.count()).select_from(Order))
    assert stored is not None
    assert (stored.status, orders) == ("open", 0)
    assert len(await sender.send(store, user, draft.id)) == 2
