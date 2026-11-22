"""Catalog's tasks: parse a price list and rebuild listings after markup edits."""

from typing import Any

from gorbusha.core.tasks.declaration import TaskHandler
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.recompute import RecomputeListings
from gorbusha.features.catalog.application.tasks import (
    PARSE_PRICE_LIST,
    RECOMPUTE_LISTINGS,
    ParsePriceListPayload,
    RecomputePayload,
)


def task_handlers(
    importer: PriceListImporter, recompute: RecomputeListings
) -> tuple[TaskHandler[Any], ...]:
    """The handlers of catalog's tasks in this process."""

    async def parse(payload: ParsePriceListPayload) -> None:
        if payload.org_id is None:
            return
        await importer.run(payload.home, payload.org_id, payload.price_list_id, payload.file_key)

    async def rebuild(payload: RecomputePayload) -> None:
        await recompute.run(payload)

    return (
        TaskHandler(PARSE_PRICE_LIST, parse),
        TaskHandler(RECOMPUTE_LISTINGS, rebuild),
    )
