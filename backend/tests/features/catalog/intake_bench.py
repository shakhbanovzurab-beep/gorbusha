"""The price-list reader the catalogue's tests read files with: the code alone, no model."""

from decimal import Decimal

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.price_reading import PriceListReading
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.infrastructure.price_intake.build import PriceIntake
from tests.support.unused_objects import UNUSED_OBJECTS

RATES = {"USD": Decimal(90), "EUR": Decimal(100)}


async def _rate(currency: str) -> Decimal | None:
    return RATES.get(currency)


def code_reader() -> PriceListReading:
    """The intake without a model: what a deployment without one reads."""
    return PriceListReading(PriceIntake(None, None, None), _rate)


def catalog_writer(transactions: Transactions) -> PriceListImporter:
    """The importer as the write side's tests use it: no bucket, the code's reader."""
    return PriceListImporter(
        transactions,
        UNUSED_OBJECTS,
        EventOutbox(EventTypes([PriceListUpdated, PriceChanged])),
        code_reader(),
    )
