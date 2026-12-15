"""The person's folders nest, carry an icon and a colour, and follow a rename (ADR 0100)."""

import pytest
from redis.asyncio import Redis

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.mail.application.organizing import (
    FolderChange,
    FolderWanted,
    MailOrganizing,
)
from gorbusha.features.mail.application.reads import MailReads
from gorbusha.features.mail.application.sync import MailSync
from gorbusha.features.mail.application.sync_store import SyncStore
from tests.features.mail.test_reads import nothing
from tests.features.mail.world import MemoryGate, account, locks_of, server
from tests.harness.database_access import DatabaseAccess
from tests.support.unused_objects import UNUSED_OBJECTS


async def test_subfolders_are_created_kept_by_sync_and_renamed_with_their_parent(
    db: DatabaseAccess, valkey: Redis
) -> None:
    org_id, _ = await account(db)
    mailbox = server()
    locks = locks_of(valkey)
    gate = MemoryGate(db, mailbox, locks)
    organizing = MailOrganizing(db.transactions, gate)
    sync = MailSync(gate, SyncStore(db.transactions, UNUSED_OBJECTS), locks, nothing, nothing)
    reads = MailReads(db.transactions, UNUSED_OBJECTS)

    work = await organizing.create_folder(org_id, FolderWanted("Работа", "briefcase", "blue"))
    projects = await organizing.create_folder(org_id, FolderWanted("Проекты", parent_id=work.id))
    await sync.sync(org_id)
    await organizing.change_folder(org_id, work.id, FolderChange(name="Дела", color="red"))
    with pytest.raises(AppError) as refused:
        await organizing.delete_folder(org_id, work.id)
    own = {item.id: item for item in await reads.folders(org_id) if item.role == "other"}

    assert projects.name == "Работа/Проекты"
    assert set(mailbox.folders) >= {"&BBQENQQ7BDA-", "&BBQENQQ7BDA-/&BB8EQAQ+BDUEOgRCBEs-"}
    assert (own[work.id].leaf, own[work.id].icon, own[work.id].color) == (
        "Дела",
        "briefcase",
        "red",
    )
    assert (own[projects.id].name, own[projects.id].leaf) == ("Дела/Проекты", "Проекты")
    assert own[projects.id].parent_id == work.id
    assert refused.value.code == "folder_has_subfolders"


async def test_a_folder_moves_under_another_parent_and_back_to_the_top(
    db: DatabaseAccess, valkey: Redis
) -> None:
    org_id, _ = await account(db)
    mailbox = server()
    organizing = MailOrganizing(db.transactions, MemoryGate(db, mailbox, locks_of(valkey)))
    reads = MailReads(db.transactions, UNUSED_OBJECTS)
    clients = await organizing.create_folder(org_id, FolderWanted("Clients"))
    archive = await organizing.create_folder(org_id, FolderWanted("Old"))
    nested = await organizing.create_folder(org_id, FolderWanted("2024", parent_id=archive.id))

    await organizing.change_folder(
        org_id, archive.id, FolderChange(move=True, parent_id=clients.id)
    )
    moved = {item.id: item for item in await reads.folders(org_id)}
    on_server = set(mailbox.folders)
    with pytest.raises(AppError) as looped:
        await organizing.change_folder(
            org_id, clients.id, FolderChange(move=True, parent_id=nested.id)
        )
    await organizing.change_folder(org_id, archive.id, FolderChange(move=True, parent_id=None))
    back = {item.id: item for item in await reads.folders(org_id)}

    assert (moved[archive.id].name, moved[archive.id].parent_id) == ("Clients/Old", clients.id)
    assert moved[nested.id].name == "Clients/Old/2024"
    assert {"Clients/Old", "Clients/Old/2024"} <= on_server
    assert looped.value.code == "folder_move_into_itself"
    assert (back[archive.id].name, back[archive.id].parent_id) == ("Old", None)
    assert (back[nested.id].name, back[nested.id].parent_id) == ("Old/2024", archive.id)
