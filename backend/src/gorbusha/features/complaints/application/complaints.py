"""A person's complaints about a supplier or a store (moderation plan).

A complaint is written once, with its evidence, and only the admin may change it afterwards.
The target is the real account of the chosen kind; a person cannot complain about their own
account, and one active complaint per target and reason is enough.
"""

import re
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.complaints.application.facts import (
    AttachmentFacts,
    ComplaintDetailFacts,
    ComplaintDraft,
    ComplaintFacts,
    EventFacts,
    IncomingFile,
)
from gorbusha.features.complaints.application.notify import ComplaintNotifier
from gorbusha.features.complaints.domain.complaints import (
    MAX_ATTACHMENT_BYTES,
    MAX_ATTACHMENTS,
    MAX_DESCRIPTION,
    MAX_TOTAL_ATTACHMENT_BYTES,
    Reason,
    Status,
    TargetKind,
    reference,
)
from gorbusha.features.complaints.infrastructure.records import (
    Complaint,
    ComplaintAttachment,
    ComplaintEvent,
)
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.workspaces.contracts import PUBLIC_ACCOUNT_READER

SAFE_NAME = re.compile(r"[^0-9A-Za-z._-]+")


@dataclass(frozen=True, slots=True)
class _Stored:
    key: str
    file: IncomingFile


class Complaints:
    """One person's complaints, written under their account."""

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

    async def create(
        self, home: Home, account_id: UUID, user_id: UUID, draft: ComplaintDraft
    ) -> ComplaintDetailFacts:
        """File the complaint with its evidence and confirm it to the person."""
        target_type = _target_type(draft.target_type)
        reason = _reason(draft.reason)
        description = _description(draft.description)
        _check_files(draft.files)
        target_name, reporter_name, reporter_email = await self._precheck(
            home, account_id, user_id, target_type, draft.target_id, reason
        )
        complaint_id = new_id()
        stored = await self._store(home, account_id, complaint_id, draft.files)
        try:
            async with self._transactions.begin(
                TenancyScope(home, user_id, account_id)
            ) as session:
                number = int(
                    str(await session.scalar(select(func.nextval("complaint_number_seq"))))
                )
                now = datetime.now(UTC)
                row = Complaint(
                    id=complaint_id,
                    number=number,
                    account_id=account_id,
                    submitted_by=user_id,
                    reporter_name=reporter_name,
                    reporter_email=reporter_email,
                    target_type=target_type.value,
                    target_id=draft.target_id,
                    target_name=target_name,
                    reason=reason.value,
                    description=description,
                    status=Status.NEW.value,
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
                await session.flush()
                _attachments(session, row, stored, now)
                await self._notifier.received(
                    session, user_id, reference(home.value, number), target_name
                )
        except IntegrityError as error:
            await self._forget(home, stored)
            raise AppError("complaint_already_open", HTTPStatus.CONFLICT) from error
        except Exception:
            await self._forget(home, stored)
            raise
        return await self.get(home, account_id, complaint_id)

    async def list(self, home: Home, account_id: UUID) -> tuple[ComplaintFacts, ...]:
        """The account's complaints, newest first."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(Complaint)
                    .where(Complaint.account_id == account_id)
                    .order_by(Complaint.created_at.desc(), Complaint.id.desc())
                )
            )
            attachments = await _attachments_of(session, [row.id for row in rows])
        urls = await self._urls(home, attachments)
        return tuple(
            _facts(home, row, attachments.get(row.id, ()), urls) for row in rows
        )

    async def get(
        self, home: Home, account_id: UUID, complaint_id: UUID
    ) -> ComplaintDetailFacts:
        """One complaint of the account with its visible history."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            row = await session.get(Complaint, complaint_id)
            if row is None or row.account_id != account_id:
                raise not_found()
            attachments = await _attachments_of(session, [row.id])
            events = list(
                await session.scalars(
                    select(ComplaintEvent)
                    .where(
                        ComplaintEvent.complaint_id == complaint_id,
                        ComplaintEvent.internal.is_(False),
                    )
                    .order_by(ComplaintEvent.created_at, ComplaintEvent.id)
                )
            )
        urls = await self._urls(home, attachments)
        return ComplaintDetailFacts(
            complaint=_facts(home, row, attachments.get(row.id, ()), urls),
            events=tuple(_event(event) for event in events),
        )

    async def _precheck(  # noqa: PLR0913, PLR0917 — the target and the reporter's context
        self,
        home: Home,
        account_id: UUID,
        user_id: UUID,
        target_type: TargetKind,
        target_id: UUID,
        reason: Reason,
    ) -> tuple[str, str, str]:
        if target_id == account_id:
            raise AppError("complaint_own_account", HTTPStatus.UNPROCESSABLE_ENTITY)
        async with self._transactions.begin(
            TenancyScope(home, user_id, account_id), read_only=True
        ) as session:
            target = await self._ports.get(PUBLIC_ACCOUNT_READER).public_account(
                session, target_id
            )
            if target is None or target.kind.value != target_type.value:
                raise AppError("complaint_target_not_found", HTTPStatus.NOT_FOUND)
            profile = await self._ports.get(ACCOUNT_PROFILE_READER).profile(session, user_id)
            exists = await session.scalar(
                select(Complaint.id).where(
                    Complaint.submitted_by == user_id,
                    Complaint.target_type == target_type.value,
                    Complaint.target_id == target_id,
                    Complaint.reason == reason.value,
                    Complaint.status.not_in((Status.REJECTED.value, Status.CLOSED.value)),
                )
            )
        if exists is not None:
            raise AppError("complaint_already_open", HTTPStatus.CONFLICT)
        name = "" if profile is None else profile.display_name
        email = "" if profile is None or profile.email is None else profile.email
        return target.name, name, email

    async def _store(
        self, home: Home, account_id: UUID, complaint_id: UUID, files: Sequence[IncomingFile]
    ) -> tuple[_Stored, ...]:
        stored: list[_Stored] = []
        for file in files:
            key = _key(account_id, complaint_id, file.name)
            await self._objects[home].put(key, file.body, content_type=file.content_type)
            stored.append(_Stored(key, file))
        return tuple(stored)

    async def _forget(self, home: Home, stored: Sequence[_Stored]) -> None:
        for item in stored:
            with suppress(Exception):
                await self._objects[home].delete(item.key)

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


def _target_type(value: str) -> TargetKind:
    try:
        return TargetKind(value)
    except ValueError as error:
        raise AppError("complaint_target_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error


def _reason(value: str) -> Reason:
    try:
        return Reason(value)
    except ValueError as error:
        raise AppError("complaint_reason_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error


def _description(value: str) -> str:
    text = value.strip()
    if not 1 <= len(text) <= MAX_DESCRIPTION:
        raise AppError("complaint_description_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return text


def _check_files(files: Sequence[IncomingFile]) -> None:
    if len(files) > MAX_ATTACHMENTS:
        raise AppError("too_many_attachments", HTTPStatus.UNPROCESSABLE_ENTITY)
    total = 0
    for file in files:
        if not 1 <= len(file.body) <= MAX_ATTACHMENT_BYTES:
            raise AppError("attachment_too_large", HTTPStatus.UNPROCESSABLE_ENTITY)
        total += len(file.body)
    if total > MAX_TOTAL_ATTACHMENT_BYTES:
        raise AppError("attachments_total_too_large", HTTPStatus.UNPROCESSABLE_ENTITY)


def _key(account_id: UUID, complaint_id: UUID, name: str) -> str:
    safe = SAFE_NAME.sub("_", name.rsplit("/", 1)[-1])[-120:]
    return f"complaints/{account_id}/{complaint_id}/{new_id().hex}-{safe}"


def _attachments(
    session: AsyncSession, row: Complaint, stored: Sequence[_Stored], now: datetime
) -> None:
    for item in stored:
        session.add(
            ComplaintAttachment(
                id=new_id(),
                complaint_id=row.id,
                account_id=row.account_id,
                name=item.file.name[:255],
                size_bytes=len(item.file.body),
                content_type=item.file.content_type[:255],
                object_key=item.key,
                created_at=now,
            )
        )


async def _attachments_of(
    session: AsyncSession, complaint_ids: Sequence[UUID]
) -> dict[UUID, list[ComplaintAttachment]]:
    if not complaint_ids:
        return {}
    rows = list(
        await session.scalars(
            select(ComplaintAttachment)
            .where(ComplaintAttachment.complaint_id.in_(list(complaint_ids)))
            .order_by(ComplaintAttachment.created_at, ComplaintAttachment.id)
        )
    )
    grouped: dict[UUID, list[ComplaintAttachment]] = {}
    for row in rows:
        grouped.setdefault(row.complaint_id, []).append(row)
    return grouped


def _facts(
    home: Home,
    row: Complaint,
    attachments: Sequence[ComplaintAttachment],
    urls: Mapping[UUID, str],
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
                url=urls.get(item.id),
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


def not_found() -> AppError:
    return AppError("complaint_not_found", HTTPStatus.NOT_FOUND)
