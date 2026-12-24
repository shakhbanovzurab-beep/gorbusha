"""Server-built catalogue exports: create, status and the build task (G1.6c)."""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.catalog.application.catalog_query import (
    CatalogFilters,
    CatalogSort,
    StockFilter,
)
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.export_files import (
    EXTENSIONS,
    FIELDS,
    TYPES,
    build_export,
)
from gorbusha.features.catalog.application.export_lines import (
    ExportLine,
    export_lines,
    offer_conditions,
    product_filters,
)
from gorbusha.features.catalog.application.tasks import (
    BUILD_EXPORT,
    BuildExportPayload,
    CatalogTaskSender,
)
from gorbusha.features.catalog.infrastructure.work_records import CatalogExport

MAX_KEYS = 5_000
CHOSEN = "offer_ids"
LIFETIME = timedelta(days=1)
SUPPORTED = frozenset({"csv", "xlsx", "md"})
SCOPES = frozenset({"all", "filtered", "selected"})
UNFINISHED = ("queued", "running")


@dataclass(frozen=True, slots=True)
class ExportDraft:
    """What the export form sends."""

    scope: str
    export_format: str
    fields: tuple[str, ...]
    keys: tuple[str, ...] = ()
    offers: tuple[UUID, ...] = ()
    filters: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ExportFacts:
    """The export job and, when ready, its download link."""

    id: UUID
    state: str
    format: str
    download_url: str | None
    size_bytes: int | None
    expires_at: datetime | None
    error_code: str | None


class CatalogExports:
    """Creates export jobs, reads their state and builds their files."""

    def __init__(
        self,
        transactions: Transactions,
        objects: ObjectStorage,
        tasks: CatalogTaskSender,
    ) -> None:
        self._transactions = transactions
        self._objects = objects
        self._tasks = tasks
        self._reads = CatalogReads(transactions)

    async def create(self, org_id: UUID, user_id: UUID, draft: ExportDraft) -> ExportFacts:
        """Queue an export; the worker writes the file and the signed URL answers later."""
        _checked(draft)
        export_id = new_id()
        row = CatalogExport(
            id=export_id,
            org_id=org_id,
            user_id=user_id,
            state="queued",
            format=draft.export_format,
            scope=draft.scope,
            filters=_stored_filters(draft),
            keys=list(draft.keys),
            fields=list(draft.fields),
        )
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            session.add(row)
        try:
            await self._tasks.send(
                BUILD_EXPORT,
                BuildExportPayload(org_id=org_id, user_id=user_id, export_id=export_id),
            )
        except TaskQueueUnavailableError:
            await self._fail(org_id, export_id, "queue_unavailable")
            raise AppError("export_unavailable", HTTPStatus.SERVICE_UNAVAILABLE) from None
        return ExportFacts(export_id, "queued", draft.export_format, None, None, None, None)

    async def status(self, org_id: UUID, user_id: UUID, export_id: UUID) -> ExportFacts:
        """The job's state and, when ready, a signed download link."""
        row = await self._row(org_id, user_id, export_id)
        if row.state != "ready" or row.object_key is None:
            return ExportFacts(
                row.id, row.state, row.format, None, row.size_bytes, row.expires_at, row.error_code
            )
        signed = await self._objects.presign_get(
            row.object_key,
            filename=f"catalog-{row.id}.{EXTENSIONS[row.format]}",
            disposition=Disposition.ATTACHMENT,
            content_type=TYPES[row.format],
        )
        return ExportFacts(
            row.id, row.state, row.format, signed.url, row.size_bytes, row.expires_at, None
        )

    async def run(self, org_id: UUID, user_id: UUID, export_id: UUID) -> None:
        """Build the file in the worker and mark the job ready or failed. A job left `running`
        is a repeated delivery after its worker died: the same file is written again."""
        row = await self._row(org_id, user_id, export_id)
        if row.state not in UNFINISHED:
            return
        await self._set_state(org_id, export_id, "running")
        try:
            filters = _filters_from(row)
            exported = await self._reads.all_rows(org_id, product_filters(filters))
            offers = await self._reads.offers_for_keys(
                org_id, [item.key for item in exported], offer_conditions(filters)
            )
            data, content_type, extension = await asyncio.to_thread(
                _file_of, row, export_lines(exported, offers, filters.sort)
            )
            key = f"exports/{user_id}/{export_id}.{extension}"
            await self._objects.put(key, data, content_type=content_type)
        except Exception as error:  # noqa: BLE001 — the failed job is a code, not a trace
            await self._fail(org_id, export_id, _failure_code(error))
            return
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            record = await session.get(CatalogExport, export_id, with_for_update=True)
            if record is None:
                return
            record.state = "ready"
            record.object_key = key
            record.size_bytes = len(data)
            record.finished_at = now
            record.expires_at = now + LIFETIME
            record.error_code = None

    async def abandon(self, org_id: UUID, export_id: UUID) -> None:
        """Close a job no worker will finish, so that the person waiting for it can repeat it."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            record = await session.get(CatalogExport, export_id, with_for_update=True)
            if record is not None and record.state in UNFINISHED:
                _close(record, "export_failed")

    async def _row(self, org_id: UUID, user_id: UUID, export_id: UUID) -> CatalogExport:
        async with self._transactions.begin(
            TenancyScope(user_id, org_id), read_only=True
        ) as session:
            row = await session.scalar(
                select(CatalogExport).where(
                    CatalogExport.id == export_id,
                    CatalogExport.org_id == org_id,
                    CatalogExport.user_id == user_id,
                )
            )
        if row is None:
            raise AppError("export_not_found", HTTPStatus.NOT_FOUND)
        return row

    async def _set_state(self, org_id: UUID, export_id: UUID, state: str) -> None:
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            record = await session.get(CatalogExport, export_id, with_for_update=True)
            if record is not None:
                record.state = state

    async def _fail(self, org_id: UUID, export_id: UUID, code: str) -> None:
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            record = await session.get(CatalogExport, export_id, with_for_update=True)
            if record is not None:
                _close(record, code)


def _file_of(row: CatalogExport, lines: Sequence[ExportLine]) -> tuple[bytes, str, str]:
    return build_export(row.format, row.fields, lines)


def _stored_filters(draft: ExportDraft) -> dict[str, object]:
    """The toolbar as the job keeps it, with the chosen positions of their products."""
    stored = {name: value for name, value in draft.filters.items() if name != CHOSEN}
    if draft.offers:
        stored[CHOSEN] = [str(item) for item in draft.offers]
    return stored


def _close(record: CatalogExport, code: str) -> None:
    record.state = "failed"
    record.error_code = code
    record.finished_at = datetime.now(UTC)


def _checked(draft: ExportDraft) -> None:
    if draft.export_format not in SUPPORTED:
        raise AppError("export_format_unsupported", HTTPStatus.UNPROCESSABLE_ENTITY)
    if draft.scope not in SCOPES:
        raise AppError("export_scope_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if draft.scope == "selected" and not 1 <= len(draft.keys) <= MAX_KEYS:
        raise AppError("export_keys_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if not draft.fields or any(field not in FIELDS for field in draft.fields):
        raise AppError("export_fields_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)


def _failure_code(error: Exception) -> str:
    if isinstance(error, ValueError):
        return "export_filters_invalid"
    return "export_failed"


def _filters_from(row: CatalogExport) -> CatalogFilters:
    """Rebuild the stored toolbar into typed filters; a bad shape fails the job."""
    raw = row.filters
    return CatalogFilters(
        query=None if raw.get("query") is None else str(raw["query"]),
        categories=tuple(str(item) for item in raw.get("categories", [])),
        vendors=tuple(UUID(str(item)) for item in raw.get("vendors", [])),
        stock=StockFilter(str(raw.get("stock", "all"))),
        min_price=None if raw.get("min_price") is None else Decimal(str(raw["min_price"])),
        max_price=None if raw.get("max_price") is None else Decimal(str(raw["max_price"])),
        min_offers=int(raw.get("min_offers", 1)),
        price_list_id=(
            None if raw.get("price_list_id") is None else UUID(str(raw["price_list_id"]))
        ),
        keys=tuple(row.keys),
        offer_ids=tuple(UUID(str(item)) for item in raw.get(CHOSEN, [])),
        sort=CatalogSort(str(raw.get("sort", "name"))),
    )
