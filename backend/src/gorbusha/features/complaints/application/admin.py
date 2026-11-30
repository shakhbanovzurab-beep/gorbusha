"""The admin's complaint queue across both homes (moderation plan)."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

from sqlalchemy import Select, Text, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.complaints.application.complaints import _attachments_of, not_found
from gorbusha.features.complaints.application.facts import (
    AdminQuery,
    AttachmentFacts,
    ComplaintDetailFacts,
    ComplaintFacts,
    ComplaintPage,
    EventFacts,
    HistoryEntry,
    Sanction,
    StatusChange,
)
from gorbusha.features.complaints.application.notify import ComplaintNotifier
from gorbusha.features.complaints.domain.complaints import (
    EventKind,
    Status,
    reference,
)
from gorbusha.features.complaints.infrastructure.records import (
    Complaint,
    ComplaintAttachment,
    ComplaintEvent,
)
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
        transactions: HomeTransactions,
        ports: PortDirectory,
        objects: Mapping[Home, ObjectStorage],
        notifier: ComplaintNotifier,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._objects = objects
        self._notifier = notifier

    async def list(self, query: AdminQuery) -> ComplaintPage:
        """Every matching complaint of both homes, newest first, with counts."""
        rows: list[tuple[Home, Complaint]] = []
        counts = {status: 0 for status in (*STATUSES, "all")}
        for home in Home:
            async with self._transactions.begin(
                TenancyScope(home), read_only=True, operator=True
            ) as session:
                statement = self._filter(select(Complaint), query)
                found = list(
                    await session.scalars(
                        statement.order_by(Complaint.created_at.desc(), Complaint.id.desc())
                        .limit(LIMIT)
                    )
                )
                rows.extend((home, row) for row in found)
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
        rows.sort(key=lambda item: item[1].created_at, reverse=True)
        return ComplaintPage(
            items=tuple(_facts(home, row) for home, row in rows[:LIMIT]),
            counts=counts,
        )

    async def detail(self, complaint_id: UUID) -> ComplaintDetailFacts:
        """One complaint with every event, evidence, the target and its earlier complaints."""
        home = await self.find_home(complaint_id)
        async with self._transactions.begin(
            TenancyScope(home), read_only=True, operator=True
        ) as session:
            row = await session.get(Complaint, complaint_id)
            if row is None:
                raise not_found()
            attachments = await _attachments_of(session, [row.id])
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
        urls = await self._urls(home, attachments)
        return ComplaintDetailFacts(
            complaint=_facts(home, row, attachments.get(row.id, ()), urls),
            events=tuple(_event(event) for event in events),
            target_status=None if target is None else target.status.value,
            target_owner_id=_owner(members),
            target_history=tuple(_facts(home, item) for item in past),
        )

    async def change_status(
        self, complaint_id: UUID, change: StatusChange
    ) -> ComplaintDetailFacts:
        """Move the status, write the resolution and tell the reporter."""
        status = _checked_status(change.status)
        resolution = (change.resolution or "").strip()[:5000]
        home = await self.find_home(complaint_id)
        async with self._transactions.begin(
            TenancyScope(home), operator=True
        ) as session:
            row = await session.get(Complaint, complaint_id, with_for_update=True)
            if row is None:
                raise not_found()
            row.status = status.value
            if change.resolution is not None:
                row.resolution = resolution
            row.updated_at = datetime.now(UTC)
            _append(session, row, EventKind.STATUS, status.value, internal=False)
            await self._notifier.status_changed(
                session,
                row.submitted_by,
                reference(home.value, row.number),
                status.value,
                row.resolution,
            )
        return await self.detail(complaint_id)

    async def history(
        self, complaint_id: UUID, entry: HistoryEntry
    ) -> ComplaintDetailFacts:
        """Keep a note, request details from the reporter or warn the reported account."""
        body = entry.body.strip()
        if not 1 <= len(body) <= 5000:
            raise AppError("complaint_event_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        home = await self.find_home(complaint_id)
        async with self._transactions.begin(
            TenancyScope(home), operator=True
        ) as session:
            row = await session.get(Complaint, complaint_id, with_for_update=True)
            if row is None:
                raise not_found()
            now = datetime.now(UTC)
            kind = EventKind(entry.kind)
            _append(session, row, kind, body, internal=kind is EventKind.COMMENT, now=now)
            row.updated_at = now
            if kind is EventKind.REQUEST_INFO:
                row.status = Status.REVIEWING.value
                await self._notifier.requested(
                    session, row.submitted_by, reference(home.value, row.number), body
                )
            if kind is EventKind.WARNING:
                await self._warn_target(session, row, home, body)
        return await self.detail(complaint_id)

    async def sanction(self, complaint_id: UUID, sanction: Sanction) -> ComplaintDetailFacts:
        """Pause, block or reinstate the reported account and record it."""
        reason = sanction.reason.strip()
        if not 1 <= len(reason) <= 500:
            raise AppError("complaint_sanction_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        home = await self.find_home(complaint_id)
        async with self._transactions.begin(
            TenancyScope(home), operator=True
        ) as session:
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
        async with self._transactions.begin(
            TenancyScope(home), operator=True
        ) as session:
            row = await session.get(Complaint, complaint_id, with_for_update=True)
            if row is None:
                raise not_found()
            now = datetime.now(UTC)
            _append(session, row, EventKind(sanction.kind), reason, internal=False, now=now)
            row.updated_at = now
            await self._warn_target(session, row, home, reason)
        return await self.detail(complaint_id)

    async def find_home(self, complaint_id: UUID) -> Home:
        """The home that holds a complaint."""
        for home in Home:
            async with self._transactions.begin(
                TenancyScope(home), read_only=True, operator=True
            ) as session:
                if await session.scalar(
                    select(Complaint.id).where(Complaint.id == complaint_id)
                ):
                    return home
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
            like = f"%{term}%"
            statement = statement.where(
                or_(
                    Complaint.reporter_name.ilike(like),
                    Complaint.target_name.ilike(like),
                    cast(Complaint.submitted_by, Text).ilike(like),
                    cast(Complaint.target_id, Text).ilike(like),
                )
            )
        return statement

    async def _warn_target(
        self, session: AsyncSession, row: Complaint, home: Home, body: str
    ) -> None:
        members = await self._ports.get(ACCOUNT_READER).members_for_operator(
            session, row.target_id
        )
        owners = [member.user_id for member in members if member.is_owner] or [
            member.user_id for member in members[:1]
        ]
        for user_id in owners:
            await self._notifier.warning(
                session,
                user_id,
                reference(home.value, row.number),
                row.target_name,
                body,
            )

    async def _urls(
        self, home: Home, attachments: Mapping[UUID, Sequence[ComplaintAttachment]]
    ) -> dict[UUID, str]:
        links: dict[UUID, str] = {}
        for rows in attachments.values():
            for row in rows:
                links[row.id] = (
                    await self._objects[home].presign_get(
                        row.object_key, filename=row.name, disposition=Disposition.ATTACHMENT
                    )
                ).url
        return links


def _checked_status(value: str) -> Status:
    try:
        return Status(value)
    except ValueError as error:
        raise AppError("complaint_status_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error


def _append(  # noqa: PLR0913 — the event's fields, each named
    session: AsyncSession,
    row: Complaint,
    kind: EventKind,
    body: str,
    *,
    internal: bool,
    now: datetime | None = None,
) -> None:
    session.add(
        ComplaintEvent(
            id=new_id(),
            complaint_id=row.id,
            account_id=row.account_id,
            actor_user_id=None,
            actor_name=ACTOR,
            kind=kind.value,
            body=body[:5000],
            internal=internal,
            created_at=now or datetime.now(UTC),
        )
    )


def _owner(members: Sequence[AccountMember]) -> UUID | None:
    for member in members:
        if member.is_owner:
            return member.user_id
    return members[0].user_id if members else None


def _facts(
    home: Home,
    row: Complaint,
    attachments: Sequence[ComplaintAttachment] = (),
    urls: Mapping[UUID, str] | None = None,
) -> ComplaintFacts:
    return ComplaintFacts(
        id=row.id,
        reference=reference(home.value, row.number),
        number=row.number,
        home=home.value,
        account_id=row.account_id,
        submitted_by=row.submitted_by,
        reporter_name=row.reporter_name,
        reporter_email=row.reporter_email,
        target_type=row.target_type,
        target_id=row.target_id,
        target_name=row.target_name,
        reason=row.reason,
        description=row.description,
        status=row.status,
        resolution=row.resolution,
        attachments=tuple(
            AttachmentFacts(
                id=item.id,
                name=item.name,
                size_bytes=item.size_bytes,
                content_type=item.content_type,
                url=None if urls is None else urls.get(item.id),
            )
            for item in attachments
        ),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _event(row: ComplaintEvent) -> EventFacts:
    return EventFacts(
        id=row.id,
        kind=row.kind,
        body=row.body,
        internal=row.internal,
        actor_name=row.actor_name,
        created_at=row.created_at,
    )
