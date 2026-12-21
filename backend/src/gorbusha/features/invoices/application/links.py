"""Publishing invoice snapshots behind three-day links, opening them and sweeping expired ones."""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import delete, select, text

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.short_links import Shortener
from gorbusha.core.storage.errors import ObjectNotFoundError
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.invoices.contracts import PublishedInvoice, SharedInvoice
from gorbusha.features.invoices.domain.links import (
    LINK_LIFETIME,
    clean_filename,
    new_token,
    object_key,
    token_hash,
)
from gorbusha.features.invoices.infrastructure.records import InvoiceLinkRecord

log = structlog.stdlib.get_logger(__name__)
PDF: Final = "application/pdf"
CHUNK: Final = 256 * 1024
# Накладная — несколько страниц; больше этого из бакета не читаем даже по живой ссылке.
MAX_PDF_BYTES: Final = 20 * 1024 * 1024
PURGE_BATCH: Final = 500
PUBLIC_LINK: Final = text("SELECT object_key, filename FROM invoices_public_link(:digest)")


@dataclass(frozen=True, slots=True)
class OpenedInvoice:
    """The snapshot a visitor receives."""

    filename: str
    pdf: bytes


class InvoiceLinkStore:
    """The `invoices.links` port and the public side of the links."""

    def __init__(
        self, transactions: Transactions, objects: ObjectStorage, base: str, shortener: Shortener
    ) -> None:
        self._transactions = transactions
        self._objects = objects
        self._base = base.rstrip("/")
        self._shortener = shortener

    async def publish(self, invoice: SharedInvoice, *, shorten: bool = False) -> PublishedInvoice:
        """Store the snapshot behind a fresh token; shorten the link meanwhile when asked."""
        link_id = new_id()
        token = new_token()
        url = f"{self._base}/v1/invoices/{token}"
        # Сокращаем, пока PDF уходит в бакет: короткая ссылка не добавляет ожидания.
        pending = asyncio.create_task(self._shortener.shorten(url)) if shorten else None
        try:
            expires_at = await self._store(invoice, link_id, token)
        except BaseException:
            if pending is not None:
                pending.cancel()
            raise
        log.info("Ссылка на накладную выдана", link_id=str(link_id), subject=invoice.subject.value)
        short_url = await pending if pending is not None else None
        return PublishedInvoice(url=url, expires_at=expires_at, short_url=short_url)

    async def _store(self, invoice: SharedInvoice, link_id: UUID, token: str) -> datetime:
        """Store the PDF first, then its row: a failed row leaves no live link to a gap."""
        key = object_key(invoice.org_id, link_id)
        expires_at = datetime.now(UTC) + LINK_LIFETIME
        await self._objects.put(key, invoice.pdf, content_type=PDF)
        scope = TenancyScope(invoice.user_id, invoice.org_id)
        try:
            async with self._transactions.begin(scope) as session:
                session.add(
                    InvoiceLinkRecord(
                        id=link_id,
                        org_id=invoice.org_id,
                        created_by=invoice.user_id,
                        subject=invoice.subject.value,
                        subject_id=invoice.subject_id,
                        token_hash=token_hash(token),
                        object_key=key,
                        filename=clean_filename(invoice.filename),
                        expires_at=expires_at,
                    )
                )
        except Exception:
            # Без строки снимок недостижим: убираем его сразу, а не ждём чистки.
            await self._objects.delete(key)
            raise
        return expires_at

    async def open(self, token: str) -> OpenedInvoice | None:
        """The live snapshot behind a token; None when the link is unknown or expired."""
        async with self._transactions.begin(TenancyScope(), read_only=True) as session:
            row = (
                (await session.execute(PUBLIC_LINK, {"digest": token_hash(token)}))
                .mappings()
                .one_or_none()
            )
        if row is None:
            return None
        try:
            pdf = await self._read(str(row["object_key"]))
        except ObjectNotFoundError:
            log.warning("Снимок накладной не найден в бакете")
            return None
        if pdf is None:
            log.warning("Снимок накладной больше допустимого размера")
            return None
        return OpenedInvoice(filename=str(row["filename"]), pdf=pdf)

    async def purge(self) -> int:
        """Delete expired snapshots and their rows, batch by batch."""
        removed = 0
        while True:
            async with self._transactions.begin(TenancyScope(), sweep=True) as session:
                rows = (
                    await session.execute(
                        select(InvoiceLinkRecord.id, InvoiceLinkRecord.object_key)
                        .where(InvoiceLinkRecord.expires_at <= datetime.now(UTC))
                        .order_by(InvoiceLinkRecord.expires_at)
                        .limit(PURGE_BATCH)
                    )
                ).all()
            if not rows:
                break
            await self._objects.delete_many([str(row.object_key) for row in rows])
            ids: list[UUID] = [row.id for row in rows]
            async with self._transactions.begin(TenancyScope(), sweep=True) as session:
                await session.execute(
                    delete(InvoiceLinkRecord).where(InvoiceLinkRecord.id.in_(ids))
                )
            removed += len(rows)
            if len(rows) < PURGE_BATCH:
                break
        log.info("Истёкшие накладные удалены", rows=removed)
        return removed

    async def _read(self, key: str) -> bytes | None:
        """The snapshot's bytes; None when it is larger than an invoice can be."""
        async with self._objects.open(key) as stream:
            if stream.info.size > MAX_PDF_BYTES:
                return None
            return b"".join([chunk async for chunk in stream.chunks(CHUNK)])
