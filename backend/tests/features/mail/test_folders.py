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
