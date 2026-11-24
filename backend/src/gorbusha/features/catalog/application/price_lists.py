"""Uploading and reading a supplier's price lists (G1.2)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select, update

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.features.catalog.application.importer import (
    drop_orphan_products,
    recompute_listings,
)
from gorbusha.features.catalog.application.tasks import (
    PARSE_PRICE_LIST,
    ParsePriceListPayload,
    ParseTaskSender,
)
from gorbusha.features.catalog.application.vendors import vendor_name
from gorbusha.features.catalog.domain.imports import PriceListKind
from gorbusha.features.catalog.infrastructure.records import (
    MarketListing,
    PriceList,
    PriceListImport,
    ProductOffer,
    Vendor,
)
from gorbusha.features.files.contracts import UPLOADS, UploadPurpose


@dataclass(frozen=True, slots=True)
class PriceListDraft:
    """What the form sends: the vendor, the kind, the uploaded object and a comment."""

    vendor_id: UUID
    kind: PriceListKind
    upload_id: UUID
    comment: str = ""


@dataclass(frozen=True, slots=True)
class ImportFacts:
    """One parse run of a price list."""

    status: str
    stats: dict[str, object]
    errors: list[dict[str, object]]
    started_at: datetime
    finished_at: datetime | None


@dataclass(frozen=True, slots=True)
class PriceListFacts:
    """A price list as the supplier's screen lists it."""

    id: UUID
    vendor_id: UUID
    vendor_name: str
    kind: str
    file_name: str
    file_size: int
    comment: str
    status: str
    items_count: int
    error_code: str | None
    uploaded_at: datetime
    processed_at: datetime | None


@dataclass(frozen=True, slots=True)
class PriceListDetail:
    """The list and its recent parse runs."""

    price_list: PriceListFacts
    imports: tuple[ImportFacts, ...]


class PriceLists:
    """Creates, replaces, lists and deletes the account's price lists."""

    def __init__(
        self, transactions: HomeTransactions, ports: PortDirectory, tasks: ParseTaskSender
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._tasks = tasks

    async def create(
        self, home: Home, org_id: UUID, user_id: UUID, draft: PriceListDraft
    ) -> PriceListFacts:
        """Claim the upload and queue its parse; the list waits in `processing`."""
        price_id = new_id()
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, user_id, org_id)) as session:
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
            facts = _facts(record, name)
        await self._enqueue(home, org_id, user_id, price_id, claimed.object_key)
        return facts

    async def replace(
        self,
        home: Home,
        org_id: UUID,
        user_id: UUID,
        price_list_id: UUID,
        upload_id: UUID,
    ) -> PriceListFacts:
        """Replace the file; the old offers stay until the new file parses."""
        async with self._transactions.begin(TenancyScope(home, user_id, org_id)) as session:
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
            facts = _facts(record, name)
        await self._enqueue(home, org_id, user_id, price_list_id, claimed.object_key)
        return facts

    async def reassign(
        self,
        home: Home,
        org_id: UUID,
        user_id: UUID,
        price_list_id: UUID,
        vendor_id: UUID,
    ) -> PriceListFacts:
        """Move the list and its offers to another vendor; a running import is refused."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, user_id, org_id)) as session:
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
                await recompute_listings(session, org_id, product_ids, now)
            return _facts(record, name)

    async def refresh(
        self, home: Home, org_id: UUID, user_id: UUID, price_list_id: UUID
    ) -> PriceListFacts:
        """Parse the stored file again; the current offers stay until the new run succeeds."""
        async with self._transactions.begin(TenancyScope(home, user_id, org_id)) as session:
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
            facts = _facts(record, name)
            file_key = record.file_key
        await self._enqueue(home, org_id, user_id, price_list_id, file_key)
        return facts

    async def list(
        self,
        home: Home,
        org_id: UUID,
        *,
        kind: str | None = None,
        vendor_id: UUID | None = None,
        status: str | None = None,
    ) -> tuple[PriceListFacts, ...]:
        """The account's price lists, newest first, with optional filters."""
        query = (
            select(PriceList, Vendor.name)
            .join(Vendor, Vendor.id == PriceList.vendor_id)
            .where(PriceList.org_id == org_id)
            .order_by(PriceList.uploaded_at.desc())
        )
        if kind is not None:
            query = query.where(PriceList.kind == kind)
        if vendor_id is not None:
            query = query.where(PriceList.vendor_id == vendor_id)
        if status is not None:
            query = query.where(PriceList.status == status)
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = await session.execute(query)
            return tuple(_facts(record, name) for record, name in rows)

    async def detail(self, home: Home, org_id: UUID, price_list_id: UUID) -> PriceListDetail:
        """The list and its five latest parse runs."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            row = (
                await session.execute(
                    select(PriceList, Vendor.name)
                    .join(Vendor, Vendor.id == PriceList.vendor_id)
                    .where(
                        PriceList.id == price_list_id,
                        PriceList.org_id == org_id,
                    )
                )
            ).one_or_none()
            if row is None:
                raise AppError("price_list_not_found", HTTPStatus.NOT_FOUND)
            imports = await session.scalars(
                select(PriceListImport)
                .where(
                    PriceListImport.org_id == org_id,
                    PriceListImport.price_list_id == price_list_id,
                )
                .order_by(PriceListImport.started_at.desc())
                .limit(5)
            )
            return PriceListDetail(
                _facts(row[0], row[1]),
                tuple(
                    ImportFacts(
                        item.status,
                        dict(item.stats),
                        list(item.errors),
                        item.started_at,
                        item.finished_at,
                    )
                    for item in imports
                ),
            )

    async def delete(self, home: Home, org_id: UUID, price_list_id: UUID) -> None:
        """Remove the list, its offers and listings; products left without offers go too."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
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
            await session.execute(
                delete(MarketListing).where(
                    MarketListing.org_id == org_id,
                    MarketListing.product_id.in_(product_ids),
                )
            )
            await drop_orphan_products(session, org_id, product_ids)
            await recompute_listings(session, org_id, product_ids, now)

    async def _enqueue(
        self,
        home: Home,
        org_id: UUID,
        user_id: UUID,
        price_list_id: UUID,
        file_key: str,
    ) -> None:
        """Queue the parse after the commit; a refused queue marks the list failed."""
        payload = ParsePriceListPayload(
            home=home,
            org_id=org_id,
            user_id=user_id,
            price_list_id=price_list_id,
            file_key=file_key,
        )
        try:
            await self._tasks.send(PARSE_PRICE_LIST, payload)
        except TaskQueueUnavailableError:
            await self._mark_failed(home, org_id, price_list_id, "queue_unavailable")
            raise

    async def _mark_failed(self, home: Home, org_id: UUID, price_list_id: UUID, code: str) -> None:
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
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


def _facts(record: PriceList, name: str) -> PriceListFacts:
    return PriceListFacts(
        id=record.id,
        vendor_id=record.vendor_id,
        vendor_name=name,
        kind=record.kind,
        file_name=record.file_name,
        file_size=record.file_size,
        comment=record.comment,
        status=record.status,
        items_count=record.items_count,
        error_code=record.error_code,
        uploaded_at=record.uploaded_at,
        processed_at=record.processed_at,
    )
