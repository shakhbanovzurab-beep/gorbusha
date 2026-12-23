"""Uploading, replacing and removing a supplier's price lists (G1.2)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select, update

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.catalog.application.listing_rebuild import (
    drop_orphan_products,
    lock_catalogue,
    recompute_listings,
)
from gorbusha.features.catalog.application.price_list_reads import PriceListFacts, price_list_facts
from gorbusha.features.catalog.application.tasks import (
    PARSE_PRICE_LIST,
    ParsePriceListPayload,
    ParseTaskSender,
)
from gorbusha.features.catalog.application.vendor_reads import vendor_name
from gorbusha.features.catalog.domain.imports import PriceListKind
from gorbusha.features.catalog.infrastructure.records import (
    PriceList,
    PriceListImport,
    ProductOffer,
)
from gorbusha.features.files.contracts import UPLOADS, UploadPurpose


@dataclass(frozen=True, slots=True)
class PriceListDraft:
    """What the form sends: the vendor, the kind, the uploaded object and a comment."""

    vendor_id: UUID
    kind: PriceListKind
    upload_id: UUID
    comment: str = ""


class PriceLists:
    """Creates, replaces, reassigns and deletes the account's price lists."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        tasks: ParseTaskSender,
        outbox: EventOutbox,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._tasks = tasks
        self._outbox = outbox

    async def create(self, org_id: UUID, user_id: UUID, draft: PriceListDraft) -> PriceListFacts:
        """Claim the upload and queue its parse; the list waits in `processing`."""
        price_id = new_id()
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            name = await vendor_name(session, org_id, draft.vendor_id)
            claimed = await self._ports.get(UPLOADS).claim(
                session, draft.upload_id, UploadPurpose.PRICE_LIST
            )
            record = PriceList(
                id=price_id,
                org_id=org_id,
                vendor_id=draft.vendor_id,
                kind=draft.kind.value,
                file_name=claimed.filename,
                file_key=claimed.object_key,
                file_size=claimed.size_bytes,
                comment=draft.comment[:2000],
                status="processing",
                items_count=0,
                uploaded_at=now,
            )
            session.add(record)
            session.add(
                PriceListImport(
                    id=new_id(), org_id=org_id, price_list_id=price_id, status="processing"
                )
            )
            facts = price_list_facts(record, name)
        await self._enqueue(org_id, user_id, price_id, claimed.object_key)
        return facts

    async def replace(
        self,
        org_id: UUID,
        user_id: UUID,
        price_list_id: UUID,
        upload_id: UUID,
    ) -> PriceListFacts:
        """Replace the file; the old offers stay until the new file parses."""
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            record = await session.get(PriceList, price_list_id, with_for_update=True)
            if record is None:
                raise AppError("price_list_not_found", HTTPStatus.NOT_FOUND)
            name = await vendor_name(session, org_id, record.vendor_id)
            claimed = await self._ports.get(UPLOADS).claim(
                session, upload_id, UploadPurpose.PRICE_LIST
            )
            record.file_name = claimed.filename
            record.file_key = claimed.object_key
            record.file_size = claimed.size_bytes
            record.status = "processing"
            record.error_code = None
            record.items_count = 0
            record.processed_at = None
            session.add(
                PriceListImport(
                    id=new_id(),
                    org_id=org_id,
                    price_list_id=price_list_id,
                    status="processing",
                )
            )
            facts = price_list_facts(record, name)
        await self._enqueue(org_id, user_id, price_list_id, claimed.object_key)
        return facts

    async def reassign(
        self,
        org_id: UUID,
        user_id: UUID,
        price_list_id: UUID,
        vendor_id: UUID,
    ) -> PriceListFacts:
        """Move the list and its offers to another vendor; a running import is refused."""
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            await lock_catalogue(session, org_id)
            record = await session.get(PriceList, price_list_id, with_for_update=True)
            if record is None:
                raise AppError("price_list_not_found", HTTPStatus.NOT_FOUND)
            if record.status == "processing":
                raise AppError("price_list_processing", HTTPStatus.CONFLICT)
            name = await vendor_name(session, org_id, vendor_id)
            if record.vendor_id != vendor_id:
                product_ids = set(
                    await session.scalars(
                        select(ProductOffer.product_id).where(
                            ProductOffer.org_id == org_id,
                            ProductOffer.price_list_id == price_list_id,
                        )
                    )
                )
                record.vendor_id = vendor_id
                await session.execute(
                    update(ProductOffer)
                    .where(
                        ProductOffer.org_id == org_id,
                        ProductOffer.price_list_id == price_list_id,
                    )
                    .values(vendor_id=vendor_id)
                )
                await recompute_listings(session, org_id, product_ids, self._outbox)
            return price_list_facts(record, name)

    async def refresh(self, org_id: UUID, user_id: UUID, price_list_id: UUID) -> PriceListFacts:
        """Parse the stored file again; the current offers stay until the new run succeeds."""
        async with self._transactions.begin(TenancyScope(user_id, org_id)) as session:
            record = await session.get(PriceList, price_list_id, with_for_update=True)
            if record is None:
                raise AppError("price_list_not_found", HTTPStatus.NOT_FOUND)
            if record.status == "processing":
                raise AppError("price_list_processing", HTTPStatus.CONFLICT)
            name = await vendor_name(session, org_id, record.vendor_id)
            record.status = "processing"
            record.error_code = None
            record.items_count = 0
            record.processed_at = None
            session.add(
                PriceListImport(
                    id=new_id(),
                    org_id=org_id,
                    price_list_id=price_list_id,
                    status="processing",
                )
            )
            facts = price_list_facts(record, name)
            file_key = record.file_key
        await self._enqueue(org_id, user_id, price_list_id, file_key)
        return facts

    async def delete(self, org_id: UUID, price_list_id: UUID) -> None:
        """Remove the list, its offers and listings; products left without offers go too."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_catalogue(session, org_id)
            record = await session.get(PriceList, price_list_id, with_for_update=True)
            if record is None:
                raise AppError("price_list_not_found", HTTPStatus.NOT_FOUND)
            product_ids = set(
                await session.scalars(
                    select(ProductOffer.product_id).where(
                        ProductOffer.org_id == org_id,
                        ProductOffer.price_list_id == price_list_id,
                    )
                )
            )
            await session.execute(
                delete(PriceList).where(PriceList.id == price_list_id, PriceList.org_id == org_id)
            )
            await drop_orphan_products(session, org_id, product_ids)
            await recompute_listings(session, org_id, product_ids, self._outbox)

    async def _enqueue(
        self,
        org_id: UUID,
        user_id: UUID,
        price_list_id: UUID,
        file_key: str,
    ) -> None:
        """Queue the parse after the commit; a refused queue marks the list failed."""
        payload = ParsePriceListPayload(
            org_id=org_id,
            user_id=user_id,
            price_list_id=price_list_id,
            file_key=file_key,
        )
        try:
            await self._tasks.send(PARSE_PRICE_LIST, payload)
        except TaskQueueUnavailableError:
            await self._mark_failed(org_id, price_list_id, "queue_unavailable")
            raise

    async def _mark_failed(self, org_id: UUID, price_list_id: UUID, code: str) -> None:
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            record = await session.get(PriceList, price_list_id, with_for_update=True)
            if record is not None:
                record.status = "failed"
                record.error_code = code
                record.processed_at = now
            current = await session.scalar(
                select(PriceListImport)
                .where(
                    PriceListImport.org_id == org_id,
                    PriceListImport.price_list_id == price_list_id,
                )
                .order_by(PriceListImport.started_at.desc())
                .limit(1)
                .with_for_update()
            )
            if current is not None:
                current.status = "failed"
                current.finished_at = now
