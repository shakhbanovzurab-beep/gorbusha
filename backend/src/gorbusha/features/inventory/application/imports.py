"""Importing a store's price-list upload into its manual products (2026-12-08, 2026-12-12).

The upload is claimed in the request and read in the background on the bulk queue: the
catalogue's reader (`PRICE_LIST_READER`) may ask a model, which takes longer than a request
may. The cabinet follows the job until it is done. Rows are upserted by SKU; a replace
import also removes the manual goods the new list no longer names.
"""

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
from gorbusha.features.catalog.contracts.price_lists import PRICE_LIST_READER
from gorbusha.features.files.contracts import UPLOADS, UploadPurpose
from gorbusha.features.inventory.application.import_apply import (
    ImportBatch,
    ImportSummary,
    apply_import_rows,
)
from gorbusha.features.inventory.application.import_rows import import_row
from gorbusha.features.inventory.application.tasks import (
    IMPORT_PRICE_LIST,
    ImportPriceListPayload,
    InventoryTaskSender,
)
from gorbusha.features.inventory.domain.imports import MAX_ROWS, ImportRow, RowProblem
from gorbusha.features.inventory.infrastructure.import_jobs import ImportJob, ImportJobs

MAX_BYTES = 20 * 1024 * 1024
log = structlog.stdlib.get_logger(__name__)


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
        """Claim the upload and queue its import; the job answers how far it got."""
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
        """The account's job; an unknown or expired one is 404."""
        job = await self._jobs.get(org_id, job_id)
        if job is None:
            raise AppError("store_import_not_found", HTTPStatus.NOT_FOUND)
        return job

    async def run(self, payload: ImportPriceListPayload) -> None:
        """Read the upload and write its rows; the job ends done or failed with a code."""
        if payload.org_id is None:
            return
        org_id = payload.org_id
        try:
            data = await _bytes_of(self._objects, payload.object_key)
        except ObjectNotFoundError:
            await self._jobs.put(org_id, ImportJob(payload.job_id, "failed", error="file_missing"))
            return
        try:
            summary = await self.import_bytes(
                org_id, payload.filename, data, replace=payload.replace
            )
        except AppError as error:
            await self._jobs.put(org_id, ImportJob(payload.job_id, "failed", error=error.code))
            return
        except Exception:
            await self._jobs.put(org_id, ImportJob(payload.job_id, "failed", error="import_failed"))
            raise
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

    async def import_bytes(
        self, org_id: UUID, filename: str, data: bytes, *, replace: bool = False
    ) -> ImportSummary:
        """Read a file with the catalogue's reader and apply its rows."""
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
        batch = ImportBatch(tuple(rows), tuple(problems), skipped, replace)
        return await apply_import_rows(self._transactions, self._ports, org_id, batch)


async def _bytes_of(objects: ObjectStorage, key: str) -> bytes:
    async with objects.open(key) as stream:
        chunks = [chunk async for chunk in stream.chunks(1024 * 1024)]
    return b"".join(chunks)


__all__ = ["MAX_BYTES", "ImportSummary", "StoreProductImports"]
