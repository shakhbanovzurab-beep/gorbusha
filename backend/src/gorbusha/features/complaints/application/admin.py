"""The admin's complaint queue (moderation plan)."""

from collections.abc import Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

from sqlalchemy import Select, Text, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.search import fields_condition
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.complaints.application.complaint_facts import (
    complaint_facts,
    event_facts,
    not_found,
)
from gorbusha.features.complaints.application.evidence import ComplaintFiles, attachments_of
from gorbusha.features.complaints.application.facts import (
    AdminQuery,
    ComplaintDetailFacts,
    ComplaintPage,
    HistoryEntry,
    Sanction,
    StatusChange,
)
from gorbusha.features.complaints.application.notify import ComplaintNotifier
from gorbusha.features.complaints.domain.complaints import EventKind, Status, reference
from gorbusha.features.complaints.infrastructure.records import Complaint, ComplaintEvent
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_MODERATION,
    ACCOUNT_READER,
    PUBLIC_ACCOUNT_READER,
    AccountMember,
)

LIMIT = 100
PAST = 8
ACTOR = "Администратор"
STATUSES = tuple(status.value for status in Status)


class AdminComplaints:
    """Reads, decides and sanctions on complaints as the platform operator."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        objects: ObjectStorage,
        notifier: ComplaintNotifier,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._files = ComplaintFiles(objects)
        self._notifier = notifier

    async def list(self, query: AdminQuery) -> ComplaintPage:
        """Every matching complaint, newest first, with counts."""
        rows: list[Complaint] = []
        counts = {status: 0 for status in (*STATUSES, "all")}
        async with self._transactions.begin(
            TenancyScope(), read_only=True, operator=True
        ) as session:
            statement = self._filter(select(Complaint), query)
            found = list(
                await session.scalars(
                    statement.order_by(Complaint.created_at.desc(), Complaint.id.desc()).limit(
                        LIMIT
                    )
                )
            )
            rows.extend(found)
            for status in counts:
                counts[status] += int(
                    await session.scalar(
                        self._filter(
                            select(func.count(Complaint.id)),
                            query,
                            status=status,
                        )
                    )
                    or 0
                )
        return ComplaintPage(
            items=tuple(complaint_facts(row) for row in rows[:LIMIT]),
            counts=counts,
        )

    async def detail(self, complaint_id: UUID) -> ComplaintDetailFacts:
        """One complaint with every event, evidence, the target and its earlier complaints."""
        await self.ensure_exists(complaint_id)
        async with self._transactions.begin(
            TenancyScope(), read_only=True, operator=True
        ) as session:
            row = await session.get(Complaint, complaint_id)
            if row is None:
                raise not_found()
            attachments = await attachments_of(session, [row.id])
            events = list(
                await session.scalars(
                    select(ComplaintEvent)
                    .where(ComplaintEvent.complaint_id == complaint_id)
                    .order_by(ComplaintEvent.created_at, ComplaintEvent.id)
                )
            )
            target = await self._ports.get(PUBLIC_ACCOUNT_READER).public_account(
                session, row.target_id
            )
            members = await self._ports.get(ACCOUNT_READER).members_for_operator(
                session, row.target_id
            )
            past = list(
                await session.scalars(
                    select(Complaint)
                    .where(Complaint.target_id == row.target_id, Complaint.id != row.id)
                    .order_by(Complaint.created_at.desc())
                    .limit(PAST)
                )
            )
        urls = await self._files.links(attachments)
        return ComplaintDetailFacts(
            complaint=complaint_facts(row, attachments.get(row.id, ()), urls),
            events=tuple(event_facts(event) for event in events),
            target_status=None if target is None else target.status.value,
            target_owner_id=_owner(members),
            target_history=tuple(complaint_facts(item) for item in past),
        )

    async def change_status(self, complaint_id: UUID, change: StatusChange) -> ComplaintDetailFacts:
        """Move the status, write the resolution and tell the reporter."""
        status = _checked_status(change.status)
        resolution = (change.resolution or "").strip()[:5000]
        await self.ensure_exists(complaint_id)
        async with self._transactions.begin(TenancyScope(), operator=True) as session:
            row = await session.get(Complaint, complaint_id, with_for_update=True)
            if row is None:
                raise not_found()
            row.status = status.value
            if change.resolution is not None:
                row.resolution = resolution
            row.updated_at = datetime.now(UTC)
            _append(session, row, EventKind.STATUS, status.value, row.updated_at)
            await self._notifier.status_changed(
                session,
                row.submitted_by,
                reference(row.number),
                status.value,
                row.resolution,
            )
        return await self.detail(complaint_id)

    async def history(self, complaint_id: UUID, entry: HistoryEntry) -> ComplaintDetailFacts:
        """Keep a note, request details from the reporter or warn the reported account."""
        body = entry.body.strip()
        if not 1 <= len(body) <= 5000:
            raise AppError("complaint_event_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        await self.ensure_exists(complaint_id)
        async with self._transactions.begin(TenancyScope(), operator=True) as session:
            row = await session.get(Complaint, complaint_id, with_for_update=True)
            if row is None:
                raise not_found()
            now = datetime.now(UTC)
            kind = EventKind(entry.kind)
            _append(session, row, kind, body, now)
            row.updated_at = now
            if kind is EventKind.REQUEST_INFO:
                row.status = Status.REVIEWING.value
                await self._notifier.requested(
                    session, row.submitted_by, reference(row.number), body
                )
            if kind is EventKind.WARNING:
                await self._warn_target(session, row, body)
        return await self.detail(complaint_id)

    async def sanction(self, complaint_id: UUID, sanction: Sanction) -> ComplaintDetailFacts:
        """Pause, block or reinstate the reported account and record it."""
        reason = sanction.reason.strip()
        if not 1 <= len(reason) <= 500:
            raise AppError("complaint_sanction_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        await self.ensure_exists(complaint_id)
        async with self._transactions.begin(TenancyScope(), operator=True) as session:
            row = await session.get(Complaint, complaint_id, with_for_update=True)
            if row is None:
                raise not_found()
        moderation = self._ports.get(ACCOUNT_MODERATION)
        match sanction.kind:
            case "restrict":
                await moderation.restrict(row.target_id, reason)
            case "block":
                await moderation.block(row.target_id, reason)
            case "unblock":
                await moderation.unblock(row.target_id, reason)
        async with self._transactions.begin(TenancyScope(), operator=True) as session:
            row = await session.get(Complaint, complaint_id, with_for_update=True)
            if row is None:
                raise not_found()
            now = datetime.now(UTC)
            _append(session, row, EventKind(sanction.kind), reason, now)
            row.updated_at = now
            await self._warn_target(session, row, reason)
        return await self.detail(complaint_id)

    async def ensure_exists(self, complaint_id: UUID) -> None:
        """Refuse an unknown complaint with 404."""
        async with self._transactions.begin(
            TenancyScope(), read_only=True, operator=True
        ) as session:
            if await session.scalar(select(Complaint.id).where(Complaint.id == complaint_id)):
                return
        raise not_found()

    def _filter(
        self, statement: Select[Any], query: AdminQuery, status: str | None = None
    ) -> Select[Any]:
        wanted = query.status if status is None else status
        if wanted in STATUSES:
            statement = statement.where(Complaint.status == wanted)
        if query.target_type in {"supplier", "store"}:
            statement = statement.where(Complaint.target_type == query.target_type)
        term = (query.query or "").strip()
        if term:
            fields = [
                Complaint.reporter_name, Complaint.target_name,
                cast(Complaint.submitted_by, Text), cast(Complaint.target_id, Text),
            ]  # fmt: skip
            statement = statement.where(fields_condition(fields, term))
        return statement

    async def _warn_target(self, session: AsyncSession, row: Complaint, body: str) -> None:
        members = await self._ports.get(ACCOUNT_READER).members_for_operator(session, row.target_id)
        owners = [member.user_id for member in members if member.is_owner] or [
            member.user_id for member in members[:1]
        ]
        for user_id in owners:
            await self._notifier.warning(
                session,
                user_id,
                reference(row.number),
                row.target_name,
                body,
            )


def _checked_status(value: str) -> Status:
    try:
        return Status(value)
    except ValueError as error:
        raise AppError("complaint_status_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error


def _append(
    session: AsyncSession, row: Complaint, kind: EventKind, body: str, now: datetime
) -> None:
    """Keep a step of the history; the admin's own notes stay hidden from the reporter."""
    session.add(
        ComplaintEvent(
            id=new_id(),
            complaint_id=row.id,
            account_id=row.account_id,
            actor_user_id=None,
            actor_name=ACTOR,
            kind=kind.value,
            body=body[:5000],
            internal=kind is EventKind.COMMENT,
            created_at=now,
        )
    )


def _owner(members: Sequence[AccountMember]) -> UUID | None:
    for member in members:
        if member.is_owner:
            return member.user_id
    return members[0].user_id if members else None
