"""The person's own labels and folders: create, rename, delete (ADR 0100).

A label lives on the platform. A folder is the server's: it is created, renamed and deleted
over IMAP, and the next sync pass keeps the mirror in step; a system folder is never touched.
A folder's icon and colour are the platform's own and never reach the server.
"""

from dataclasses import dataclass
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
from gorbusha.features.mail.application.reads import folder_facts
from gorbusha.features.mail.infrastructure.client_records import Label
from gorbusha.features.mail.infrastructure.imap import ImapSession
from gorbusha.features.mail.infrastructure.message_records import Folder
from gorbusha.features.mail.infrastructure.utf7 import decode_folder, encode_folder

LABEL_MAX: Final = 100
FOLDER_MAX: Final = 100
FORBIDDEN: Final = frozenset('/.\\"%*')


@dataclass(frozen=True, slots=True)
class FolderWanted:
    """A new folder: its name, icon, colour and the person's folder it goes into."""

    name: str
    icon: str = "folder"
    color: str = "gray"
    parent_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class FolderChange:
    """What changes in a folder; None keeps it."""

    name: str | None = None
    icon: str | None = None
    color: str | None = None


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

    async def create_folder(self, org_id: UUID, wanted: FolderWanted) -> FolderFacts:
        """A folder on the server, at the top or inside one of the person's folders."""
        clean = _folder_name(wanted.name)
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            count = await session.scalar(
                select(func.count()).where(Folder.org_id == org_id, Folder.role == "other")
            )
        if (count or 0) >= FOLDER_MAX:
            raise AppError("folders_limit", HTTPStatus.CONFLICT)
        parent = None if wanted.parent_id is None else await self._folder(org_id, wanted.parent_id)
        prefix = "" if parent is None else parent.remote_name + parent.separator
        remote = prefix + encode_folder(clean)

        def work(session: ImapSession) -> None:
            session.create(remote)

        await self._gate.imap(org_id, lambda client: client.run(work))
        row = Folder(
            id=new_id(),
            org_id=org_id,
            name=decode_folder(remote)[:200],
            remote_name=remote,
            role="other",
            parent_id=None if parent is None else parent.id,
            separator="/" if parent is None else parent.separator,
            icon=wanted.icon,
            color=wanted.color,
        )
        try:
            async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
                session.add(row)
                await session.flush()
        except IntegrityError as error:
            raise AppError("folder_exists", HTTPStatus.CONFLICT) from error
        return folder_facts(row)

    async def change_folder(self, org_id: UUID, folder_id: UUID, change: FolderChange) -> None:
        """Rename a folder on the server, or change only its icon or colour on the platform."""
        row = await self._folder(org_id, folder_id)
        if change.name is not None:
            await self._rename(org_id, row, _folder_name(change.name))
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            found = await session.get(Folder, folder_id)
            if found is not None:
                found.icon = change.icon or found.icon
                found.color = change.color or found.color

    async def _rename(self, org_id: UUID, row: Folder, leaf: str) -> None:
        head, cut, _ = row.remote_name.rpartition(row.separator)
        remote = head + cut + encode_folder(leaf)
        if remote == row.remote_name:
            return

        def work(session: ImapSession) -> None:
            session.rename(row.remote_name, remote)

        await self._gate.imap(org_id, lambda client: client.run(work))
        old = row.remote_name + row.separator
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            inside = select(Folder).where(
                Folder.org_id == org_id,
                (Folder.id == row.id) | Folder.remote_name.startswith(old, autoescape=True),
            )
            # Сервер переименовал и вложенные папки: их пути меняются тем же префиксом.
            for found in await session.scalars(inside):
                found.remote_name = remote + found.remote_name[len(row.remote_name) :]
                found.name = decode_folder(found.remote_name)[:200]

    async def delete_folder(self, org_id: UUID, folder_id: UUID) -> None:
        row = await self._folder(org_id, folder_id)
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            nested = await session.scalar(
                select(func.count()).where(Folder.org_id == org_id, Folder.parent_id == folder_id)
            )
        if nested:
            raise AppError("folder_has_subfolders", HTTPStatus.CONFLICT)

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
