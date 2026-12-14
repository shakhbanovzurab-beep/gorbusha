"""Bringing stored bodies to the configured form, and re-encrypting them on rotation (ADR 0099).

`converge` runs every few minutes: with sealing on it seals the rows written before it (or
while it was off); with sealing off it opens the sealed ones, which prepares a rollback. It
does a bounded amount per run, so a large backlog spreads over several runs. `rotate` runs
weekly while `FERNET_KEYS_PREVIOUS` holds an old key and re-encrypts every sealed row under
the active key; then the runbook removes the old key. Rows are found by a read-only sweep
and changed in their store's scope, a page per transaction.
"""

from collections import defaultdict
from collections.abc import Sequence
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import ColumnElement, select

from gorbusha.core.crypto.key_ring import UndecryptableCiphertextError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.message_store import write_body, write_preview
from gorbusha.features.messaging.infrastructure.records import Conversation, Message
from gorbusha.features.messaging.infrastructure.sealing import BodySeal

PAGE: Final = 500
PAGES_PER_RUN: Final = 20
log = structlog.stdlib.get_logger(__name__)


class SealSweep:
    """Seals, opens or re-encrypts stored message bodies and previews."""

    def __init__(self, transactions: Transactions, seal: BodySeal, *, rotating: bool) -> None:
        self._transactions = transactions
        self._seal = seal
        self._rotating = rotating

    async def converge(self) -> int:
        """Move up to a bounded number of rows to the configured form; how many moved."""
        if self._seal.ring is None:
            return 0
        sealing = self._seal.sealing
        moved = await self._previews(
            Conversation.last_message_sealed.is_(None) & (Conversation.last_message_text != "")
            if sealing
            else Conversation.last_message_sealed.is_not(None)
        )
        wanted = Message.sealed_body.is_(None) if sealing else Message.sealed_body.is_not(None)
        last: UUID | None = None
        for _ in range(PAGES_PER_RUN):
            page = await self._message_page(wanted, after=last)
            if not page:
                break
            moved += await self._rewrite(page)
            last = page[-1][0]
            if len(page) < PAGE:
                break
        if moved:
            log.info("Тела сообщений приведены к настройке", sealed=sealing, rows=moved)
        return moved

    async def rotate(self) -> int:
        """Re-encrypt every sealed body under the active key while an old key remains."""
        ring = self._seal.ring
        if ring is None or not self._rotating:
            return 0
        rotated, last = 0, None
        while page := await self._message_page(Message.sealed_body.is_not(None), after=last):
            for store_org_id, ids in _by_store(page).items():
                async with self._transactions.begin(TenancyScope(org_id=store_org_id)) as session:
                    rows = await session.scalars(
                        select(Message).where(Message.id.in_(ids)).with_for_update()
                    )
                    for row in rows:
                        if row.sealed_body is None:
                            continue
                        try:
                            row.sealed_body = ring.rotate(row.sealed_body)
                            rotated += 1
                        except UndecryptableCiphertextError:
                            log.error("Тело сообщения не перешифровать: ключ утерян")
            last = page[-1][0]
            if len(page) < PAGE:
                break
        log.info("Тела сообщений перешифрованы активным ключом", rows=rotated)
        return rotated

    async def _message_page(
        self, wanted: ColumnElement[bool], *, after: UUID | None
    ) -> Sequence[tuple[UUID, UUID]]:
        query = select(Message.id, Message.store_org_id).where(wanted)
        if after is not None:
            query = query.where(Message.id > after)
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as s:
            rows = (await s.execute(query.order_by(Message.id).limit(PAGE))).all()
        return [(row[0], row[1]) for row in rows]

    async def _rewrite(self, page: Sequence[tuple[UUID, UUID]]) -> int:
        moved = 0
        for store_org_id, ids in _by_store(page).items():
            async with self._transactions.begin(TenancyScope(org_id=store_org_id)) as session:
                for row in await session.scalars(
                    select(Message).where(Message.id.in_(ids)).with_for_update()
                ):
                    body = self._seal.try_open_body(row.body, row.sealed_body)
                    if body is None:
                        # Не открывшийся шифртекст не трогаем: перезапись стёрла бы сообщение.
                        continue
                    write_body(row, body, self._seal)
                    moved += 1
        return moved

    async def _previews(self, wanted: ColumnElement[bool]) -> int:
        query = select(Conversation.id, Conversation.store_org_id).where(wanted)
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as s:
            page = [(row[0], row[1]) for row in (await s.execute(query.limit(PAGE))).all()]
        moved = 0
        for store_org_id, ids in _by_store(page).items():
            async with self._transactions.begin(TenancyScope(org_id=store_org_id)) as session:
                for row in await session.scalars(
                    select(Conversation).where(Conversation.id.in_(ids)).with_for_update()
                ):
                    if row.last_message_sealed is not None and self._seal.ring is not None:
                        try:
                            text = self._seal.ring.decrypt(row.last_message_sealed)
                        except UndecryptableCiphertextError:
                            log.error("Превью беседы не расшифровывается ни одним ключом кольца")
                            continue
                    else:
                        text = row.last_message_text
                    write_preview(row, text, self._seal)
                    moved += 1
        return moved


def _by_store(page: Sequence[tuple[UUID, UUID]]) -> dict[UUID, list[UUID]]:
    grouped: dict[UUID, list[UUID]] = defaultdict(list)
    for row_id, store_org_id in page:
        grouped[store_org_id].append(row_id)
    return grouped
