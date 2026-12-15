"""The administrator's Leo reads every supplier's offers (ADR 0098 LO-D6).

The market's search answers cheapest first; the operator may keep one supplier's offers and a
number of them, and a person is refused the read.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import PLATFORM_OPERATOR_ID
from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.channels.agent_market_admin import OffersIn, market_admin_tools
from gorbusha.features.catalog.contracts.market_offers import MarketOffer

FIRST, SECOND = uuid.uuid4(), uuid.uuid4()


def offer(supplier: uuid.UUID, price: int) -> MarketOffer:
    return MarketOffer(
        supplier_id=supplier, supplier_name=str(supplier)[:4], min_order=0,
        product_id=uuid.uuid4(), name="iPhone 18 256GB", brand="Apple", storage="256GB",
        color=None, sameness="apple|iphone 18|256gb", country="JP", countries=("JP",),
        price=Decimal(price), available=5, currency="RUB",
    )  # fmt: skip


class Market:
    async def find(self, query: str, limit: int) -> tuple[MarketOffer, ...]:
        del query, limit
        return (offer(FIRST, 90_000), offer(SECOND, 91_000), offer(FIRST, 92_000))


def context_of(user: uuid.UUID) -> ToolContext:
    return ToolContext(TenancyScope(user), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=10))


async def test_the_operator_reads_one_supplier_s_offers_and_a_person_is_refused() -> None:
    (find,) = market_admin_tools(Market())
    assert isinstance(find, ReadTool)

    one = await find.run(
        OffersIn(query="iphone 18", supplier_id=FIRST, limit=1), context_of(PLATFORM_OPERATOR_ID)
    )
    every = await find.run(OffersIn(query="iphone 18"), context_of(PLATFORM_OPERATOR_ID))
    refused = await find.run(OffersIn(query="iphone 18"), context_of(uuid.uuid4()))

    assert one.output is not None
    assert [(o.supplier_id, o.price) for o in one.output.offers] == [(FIRST, Decimal(90_000))]
    assert every.output is not None
    assert [o.price for o in every.output.offers] == [
        Decimal(90_000),
        Decimal(91_000),
        Decimal(92_000),
    ]
    assert refused.error is not None
    assert refused.error.code is ToolErrorCode.FORBIDDEN
