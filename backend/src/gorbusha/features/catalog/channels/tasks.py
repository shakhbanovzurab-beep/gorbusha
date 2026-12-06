"""Catalog's tasks: parse a price list and rebuild listings after markup edits."""

from typing import Any

from gorbusha.core.tasks.declaration import TaskHandler
from gorbusha.features.catalog.application.bulk_snapshot import CatalogSnapshots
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
    snapshots: CatalogSnapshots,
) -> tuple[TaskHandler[Any], ...]:
    """The handlers of catalog's tasks in this process."""

    async def parse(payload: ParsePriceListPayload) -> None:
        if payload.org_id is None:
            return
        await importer.run(payload.home, payload.org_id, payload.price_list_id, payload.file_key)
        # Импорт уже зафиксирован: снимок перестраивается из нового состояния, а его
        # сбой не отменяет импорт — следующий читатель соберёт снимок сам.
        await snapshots.after_import(payload.home, payload.org_id)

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
