"""Importing a store's price-list upload into its manual products (2026-12-08, 2026-12-12).

The upload is claimed in the request and read in the background on the bulk queue: the
catalogue's reader (`PRICE_LIST_READER`) may ask a model, which takes longer than a request
may. New uploads are stored as price lists whose rows replace the goods of their own file
on replace, keeping categories and new prices. The cabinet follows the job or the list.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

import structlog

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.errors import ObjectNotFoundError
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.catalog.contracts.price_lists import PRICE_LIST_READER
from gorbusha.features.files.contracts import UPLOADS, UploadPurpose
from gorbusha.features.inventory.application.import_apply import (
    ImportBatch,
    ImportSummary,
    apply_import_rows,
)
from gorbusha.features.inventory.application.import_rows import import_row
from gorbusha.features.inventory.application.price_list_store import (
    PriceListDetail,
    PriceListFacts,
    facts_of,
    is_imported,
    load_price_list_detail,
    load_price_lists,
    mark_price_list_failed,
    remove_price_list,
)
from gorbusha.features.inventory.application.tasks import (
    IMPORT_PRICE_LIST,
    ImportPriceListPayload,
    InventoryTaskSender,
)
from gorbusha.features.inventory.domain.imports import MAX_ROWS, ImportRow, RowProblem
from gorbusha.features.inventory.infrastructure.import_jobs import ImportJob, ImportJobs
from gorbusha.features.inventory.infrastructure.records import StorePriceList

MAX_BYTES = 20 * 1024 * 1024
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ImportOptions:
    """How one uploaded price list is applied to the store's goods."""

    replace: bool = False
    price_list_id: UUID | None = None
    file_key: str | None = None


class StoreProductImports:
    """Claims a price-list upload, reads it in the background and applies its rows."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        storage: tuple[ObjectStorage, ImportJobs],
        tasks: InventoryTaskSender,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._objects, self._jobs = storage
        self._tasks = tasks

    async def start(
        self, org_id: UUID, user_id: UUID, upload_id: UUID, *, replace: bool = False
    ) -> ImportJob:
        """Claim the upload and queue its legacy job import."""
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            claimed = await self._ports.get(UPLOADS).claim(
                session, upload_id, UploadPurpose.PRICE_LIST
            )
        if claimed.size_bytes > MAX_BYTES:
            raise AppError("store_import_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        job = ImportJob(id=new_id(), status="processing")
        await self._jobs.put(org_id, job)
        payload = ImportPriceListPayload(
            org_id=org_id,
            user_id=user_id,
            job_id=job.id,
            object_key=claimed.object_key,
            filename=claimed.filename,
            replace=replace,
        )
        await self._tasks.send(IMPORT_PRICE_LIST, payload)
        return job

    async def job(self, org_id: UUID, job_id: UUID) -> ImportJob:
        """The account's legacy job; an unknown or expired one is 404."""
        job = await self._jobs.get(org_id, job_id)
        if job is None:
            raise AppError("store_import_not_found", HTTPStatus.NOT_FOUND)
        return job

    async def list_price_lists(self, org_id: UUID) -> tuple[PriceListFacts, ...]:
        """The store's uploaded price lists, newest first."""
        return await load_price_lists(self._transactions, org_id)

    async def read_price_list(self, org_id: UUID, price_list_id: UUID) -> PriceListDetail:
        """One stored price list and the products it links."""
        return await load_price_list_detail(self._transactions, org_id, price_list_id)

    async def create_price_list(
        self, org_id: UUID, user_id: UUID, upload_id: UUID
    ) -> PriceListFacts:
        """Claim the upload, store a price list and queue its import."""
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            claimed = await self._ports.get(UPLOADS).claim(
                session, upload_id, UploadPurpose.PRICE_LIST
            )
            if claimed.size_bytes > MAX_BYTES:
                raise AppError("store_import_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            now = datetime.now(UTC)
            record = StorePriceList(
                id=new_id(),
                org_id=org_id,
                file_name=claimed.filename[:500],
                file_key=claimed.object_key,
                file_size=claimed.size_bytes,
                status="processing",
                items_count=0,
                uploaded_at=now,
            )
            session.add(record)
            await session.flush()
            facts = facts_of(record)
        payload = ImportPriceListPayload(
            org_id=org_id,
            user_id=user_id,
            price_list_id=record.id,
            object_key=claimed.object_key,
            filename=claimed.filename,
            replace=False,
        )
        await self._enqueue_price_list(org_id, payload)
        return facts

    async def replace_price_list_file(
        self, org_id: UUID, user_id: UUID, price_list_id: UUID, upload_id: UUID
    ) -> PriceListFacts:
        """Replace the list's file and queue its replacement import."""
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            record = await session.get(StorePriceList, price_list_id, with_for_update=True)
            if record is None or record.org_id != org_id:
                raise AppError("store_price_list_not_found", HTTPStatus.NOT_FOUND)
            claimed = await self._ports.get(UPLOADS).claim(
                session, upload_id, UploadPurpose.PRICE_LIST
            )
            if claimed.size_bytes > MAX_BYTES:
                raise AppError("store_import_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            now = datetime.now(UTC)
            record.file_name = claimed.filename[:500]
            record.file_key = claimed.object_key
            record.file_size = claimed.size_bytes
            record.status = "processing"
            record.error_code = None
            record.items_count = 0
            record.processed_at = None
            record.uploaded_at = now
            await session.flush()
            facts = facts_of(record)
        payload = ImportPriceListPayload(
            org_id=org_id,
            user_id=user_id,
            price_list_id=record.id,
            object_key=claimed.object_key,
            filename=claimed.filename,
            replace=True,
        )
        await self._enqueue_price_list(org_id, payload)
        return facts

    async def delete_price_list(self, org_id: UUID, price_list_id: UUID) -> None:
        """Remove a price list and the goods no other list links."""
        await remove_price_list(self._transactions, org_id, price_list_id)

    async def run(self, payload: ImportPriceListPayload) -> None:
        """Read the upload and write its rows; the job or list ends done or failed."""
        if payload.org_id is None:
            return
        org_id = payload.org_id
        listed = payload.price_list_id
        if listed is not None and await is_imported(self._transactions, org_id, listed):
            return
        try:
            data = await _bytes_of(self._objects, payload.object_key)
        except ObjectNotFoundError:
            await self._fail(org_id, payload, "file_missing")
            return
        try:
            options = ImportOptions(
                replace=payload.replace,
                price_list_id=payload.price_list_id,
                file_key=payload.object_key,
            )
            summary = await self.import_bytes(org_id, payload.filename, data, options)
        except AppError as error:
            await self._fail(org_id, payload, error.code)
            return
        except Exception:
            await self._fail(org_id, payload, "import_failed")
            raise
        if payload.job_id is not None:
            done = ImportJob(
                id=payload.job_id,
                status="done",
                created=summary.created,
                updated=summary.updated,
                skipped=summary.skipped,
                problems=summary.problems,
                removed=summary.removed,
            )
            await self._jobs.put(org_id, done)

    async def _fail(self, org_id: UUID, payload: ImportPriceListPayload, code: str) -> None:
        if payload.price_list_id is not None:
            await mark_price_list_failed(
                self._transactions, org_id, payload.price_list_id, payload.object_key, code
            )
        if payload.job_id is not None:
            await self._jobs.put(org_id, ImportJob(payload.job_id, "failed", error=code))

    async def _enqueue_price_list(self, org_id: UUID, payload: ImportPriceListPayload) -> None:
        try:
            await self._tasks.send(IMPORT_PRICE_LIST, payload)
        except TaskQueueUnavailableError as error:
            if payload.price_list_id is not None:
                await mark_price_list_failed(
                    self._transactions,
                    org_id,
                    payload.price_list_id,
                    payload.object_key,
                    "queue_unavailable",
                )
            raise error

    async def import_bytes(
        self,
        org_id: UUID,
        filename: str,
        data: bytes,
        options: ImportOptions | None = None,
    ) -> ImportSummary:
        """Read a file with the catalogue's reader and apply its rows."""
        options = options or ImportOptions()
        read = await self._ports.get(PRICE_LIST_READER).read(filename, data)
        if read.fatal is not None and not read.offers:
            raise AppError(f"store_import_{read.fatal}", HTTPStatus.UNPROCESSABLE_ENTITY)
        problems = [RowProblem(item.sheet, item.row, item.code) for item in read.problems]
        rows: list[ImportRow] = []
        for offer in read.offers:
            made = import_row(offer)
            if isinstance(made, RowProblem):
                problems.append(made)
            elif len(rows) >= MAX_ROWS:
                problems.append(RowProblem(offer.sheet, offer.row, "too_many_rows"))
            else:
                rows.append(made)
        skipped = read.skipped + (len(problems) - len(read.problems))
        log.info("Прайс магазина прочитан", rows=len(rows), skipped=skipped, model=read.used_model)
        batch = ImportBatch(
            tuple(rows),
            tuple(problems),
            skipped,
            options.replace,
            options.price_list_id,
            options.file_key,
        )
        return await apply_import_rows(self._transactions, self._ports, org_id, batch)


async def _bytes_of(objects: ObjectStorage, key: str) -> bytes:
    async with objects.open(key) as stream:
        chunks = [chunk async for chunk in stream.chunks(1024 * 1024)]
    return b"".join(chunks)


__all__ = ["MAX_BYTES", "ImportOptions", "ImportSummary", "StoreProductImports"]
