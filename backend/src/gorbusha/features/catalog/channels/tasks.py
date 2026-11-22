"""Catalog's tasks: parse a price list and rebuild listings after markup edits."""

from typing import Any

from gorbusha.core.tasks.declaration import TaskHandler
from gorbusha.features.catalog.application.exports import CatalogExports
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.recompute import RecomputeListings
from gorbusha.features.catalog.application.tasks import (
    BUILD_EXPORT,
    PARSE_PRICE_LIST,
    RECOMPUTE_LISTINGS,
    BuildExportPayload,
    ParsePriceListPayload,
    RecomputePayload,
)


def task_handlers(
    importer: PriceListImporter,
    recompute: RecomputeListings,
    exports: CatalogExports,
) -> tuple[TaskHandler[Any], ...]:
    """The handlers of catalog's tasks in this process."""

    async def parse(payload: ParsePriceListPayload) -> None:
        if payload.org_id is None:
            return
        await importer.run(payload.home, payload.org_id, payload.price_list_id, payload.file_key)

    async def rebuild(payload: RecomputePayload) -> None:
        await recompute.run(payload)

    async def build_export(payload: BuildExportPayload) -> None:
        if payload.org_id is None or payload.user_id is None:
            return
        await exports.run(payload.home, payload.org_id, payload.user_id, payload.export_id)

    return (
        TaskHandler(PARSE_PRICE_LIST, parse),
        TaskHandler(RECOMPUTE_LISTINGS, rebuild),
        TaskHandler(BUILD_EXPORT, build_export),
    )
