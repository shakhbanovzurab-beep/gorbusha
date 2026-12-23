"""A person's complaints about a supplier or a store (moderation plan).

A complaint is written once, with its evidence, and only the admin may change it afterwards.
The target is the real account of the chosen kind; a person cannot complain about their own
account, and one active complaint per target and reason is enough.
"""

from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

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
from gorbusha.features.complaints.application.evidence import (
    ComplaintFiles,
    attach,
    attachments_of,
    check_files,
)
from gorbusha.features.complaints.application.facts import (
    ComplaintDetailFacts,
    ComplaintDraft,
    ComplaintFacts,
)
from gorbusha.features.complaints.application.notify import ComplaintNotifier
from gorbusha.features.complaints.domain.complaints import (
    MAX_DESCRIPTION,
    Reason,
    Status,
    TargetKind,
    reference,
)
from gorbusha.features.complaints.infrastructure.records import Complaint, ComplaintEvent
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.workspaces.contracts import PUBLIC_ACCOUNT_READER


class Complaints:
    """One person's complaints, written under their account."""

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

    async def create(
        self, account_id: UUID, user_id: UUID, draft: ComplaintDraft
    ) -> ComplaintDetailFacts:
        """File the complaint with its evidence and confirm it to the person."""
        target_type = _target_type(draft.target_type)
        reason = _reason(draft.reason)
        description = _description(draft.description)
        check_files(draft.files)
        target_name, reporter_name, reporter_email = await self._precheck(
            account_id, user_id, target_type, draft.target_id, reason
        )
        complaint_id = new_id()
        stored = await self._files.store(account_id, complaint_id, draft.files)
        try:
            async with self._transactions.begin(TenancyScope(user_id, account_id)) as session:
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
                attach(session, row, stored, now)
                await self._notifier.received(session, user_id, reference(number), target_name)
        except IntegrityError as error:
            await self._files.forget(stored)
            raise AppError("complaint_already_open", HTTPStatus.CONFLICT) from error
        except Exception:
            await self._files.forget(stored)
            raise
        return await self.get(account_id, complaint_id)

    async def list(self, account_id: UUID) -> tuple[ComplaintFacts, ...]:
        """The account's complaints, newest first."""
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(Complaint)
                    .where(Complaint.account_id == account_id)
                    .order_by(Complaint.created_at.desc(), Complaint.id.desc())
                )
            )
            attachments = await attachments_of(session, [row.id for row in rows])
        urls = await self._files.links(attachments)
        return tuple(complaint_facts(row, attachments.get(row.id, ()), urls) for row in rows)

    async def get(self, account_id: UUID, complaint_id: UUID) -> ComplaintDetailFacts:
        """One complaint of the account with its visible history."""
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            row = await session.get(Complaint, complaint_id)
            if row is None or row.account_id != account_id:
                raise not_found()
            attachments = await attachments_of(session, [row.id])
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
        urls = await self._files.links(attachments)
        return ComplaintDetailFacts(
            complaint=complaint_facts(row, attachments.get(row.id, ()), urls),
            events=tuple(event_facts(event) for event in events),
        )

    async def _precheck(
        self,
        account_id: UUID,
        user_id: UUID,
        target_type: TargetKind,
        target_id: UUID,
        reason: Reason,
    ) -> tuple[str, str, str]:
        if target_id == account_id:
            raise AppError("complaint_own_account", HTTPStatus.UNPROCESSABLE_ENTITY)
        async with self._transactions.begin(
            TenancyScope(user_id, account_id), read_only=True
        ) as session:
            target = await self._ports.get(PUBLIC_ACCOUNT_READER).public_account(session, target_id)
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
