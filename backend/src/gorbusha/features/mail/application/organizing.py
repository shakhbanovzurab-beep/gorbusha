"""The person's own labels and folders: create, rename, delete (ADR 0100).

A label lives on the platform. A folder is the server's: it is created, renamed and deleted
over IMAP, and the next sync pass keeps the mirror in step; a system folder is never touched.
"""

from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.mail.application.facts import FolderFacts, LabelFacts
from gorbusha.features.mail.application.mailbox_access import MailboxGate
from gorbusha.features.mail.infrastructure.client_records import Label
from gorbusha.features.mail.infrastructure.imap import ImapSession
from gorbusha.features.mail.infrastructure.message_records import Folder
from gorbusha.features.mail.infrastructure.utf7 import encode_folder

LABEL_MAX: Final = 100
FOLDER_MAX: Final = 100
FORBIDDEN: Final = frozenset('/.\\"%*')


class MailOrganizing:
    """Labels and folders of one account."""

    def __init__(self, transactions: Transactions, gate: MailboxGate) -> None:
        self._transactions = transactions
        self._gate = gate

    async def create_label(self, org_id: UUID, name: str, color: str) -> LabelFacts:
        label_id = new_id()
        try:
            async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
                count = await session.scalar(select(func.count()).where(Label.org_id == org_id))
                if (count or 0) >= LABEL_MAX:
                    raise AppError("labels_limit", HTTPStatus.CONFLICT)
                session.add(Label(id=label_id, org_id=org_id, name=name.strip(), color=color))
                await session.flush()
        except IntegrityError as error:
            raise AppError("label_exists", HTTPStatus.CONFLICT) from error
        return LabelFacts(label_id, name.strip(), color, 0, 0)

    async def change_label(
        self, org_id: UUID, label_id: UUID, name: str | None, color: str | None
    ) -> None:
        try:
            async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
                row = await session.scalar(
                    select(Label).where(Label.id == label_id, Label.org_id == org_id)
                )
                if row is None:
                    raise AppError("label_not_found", HTTPStatus.NOT_FOUND)
                if name is not None:
                    row.name = name.strip()
                if color is not None:
                    row.color = color
                await session.flush()
        except IntegrityError as error:
            raise AppError("label_exists", HTTPStatus.CONFLICT) from error

    async def delete_label(self, org_id: UUID, label_id: UUID) -> None:
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await session.execute(delete(Label).where(Label.id == label_id, Label.org_id == org_id))

    async def create_folder(self, org_id: UUID, name: str) -> FolderFacts:
        """A top-level folder: the server's hierarchy separator differs, so none is nested."""
        clean = _folder_name(name)
        remote = encode_folder(clean)
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            count = await session.scalar(
                select(func.count()).where(Folder.org_id == org_id, Folder.role == "other")
            )
        if (count or 0) >= FOLDER_MAX:
            raise AppError("folders_limit", HTTPStatus.CONFLICT)

        def work(session: ImapSession) -> None:
            session.create(remote)

        await self._gate.imap(org_id, lambda client: client.run(work))
        folder_id = new_id()
        shown = clean
        try:
            async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
                session.add(
                    Folder(
                        id=folder_id, org_id=org_id, name=shown, remote_name=remote, role="other"
                    )
                )
                await session.flush()
        except IntegrityError as error:
            raise AppError("folder_exists", HTTPStatus.CONFLICT) from error
        return FolderFacts(folder_id, shown, "other", 0, 0)

    async def rename_folder(self, org_id: UUID, folder_id: UUID, name: str) -> None:
        row = await self._folder(org_id, folder_id)
        shown = _folder_name(name)
        remote = encode_folder(shown)

        def work(session: ImapSession) -> None:
            session.rename(row.remote_name, remote)

        await self._gate.imap(org_id, lambda client: client.run(work))
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            found = await session.get(Folder, folder_id)
            if found is not None:
                found.name, found.remote_name = shown, remote

    async def delete_folder(self, org_id: UUID, folder_id: UUID) -> None:
        row = await self._folder(org_id, folder_id)

        def work(session: ImapSession) -> None:
            session.delete(row.remote_name)

        await self._gate.imap(org_id, lambda client: client.run(work))
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await session.execute(delete(Folder).where(Folder.id == folder_id))

    async def _folder(self, org_id: UUID, folder_id: UUID) -> Folder:
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            row = await session.scalar(
                select(Folder).where(Folder.id == folder_id, Folder.org_id == org_id)
            )
        if row is None:
            raise AppError("folder_not_found", HTTPStatus.NOT_FOUND)
        if row.role != "other":
            raise AppError("system_folder", HTTPStatus.CONFLICT)
        return row


def _folder_name(name: str) -> str:
    clean = " ".join(name.split())
    if not 1 <= len(clean) <= 100 or any(char in FORBIDDEN for char in clean):
        raise AppError("folder_name_invalid", HTTPStatus.UNPROCESSABLE_CONTENT)
    return clean
