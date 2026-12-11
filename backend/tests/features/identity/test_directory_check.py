"""The inv-1 check: directory entries without an account in (§16.4, step 14)."""

from prometheus_client import CollectorRegistry

from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.application.directory_check import DirectoryCheck
from gorbusha.features.identity.domain.registration import DirectoryState
from gorbusha.features.identity.infrastructure.records import DirectoryEntry, User
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

GAUGE = "gorbusha_identity_directory_orphans"


def orphans(registry: CollectorRegistry) -> float | None:
    return registry.get_sample_value(GAUGE, {})


async def test_an_old_entry_without_its_account_is_counted(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    lost, fresh, written, freed = new_id(), new_id(), new_id(), new_id()
    async with db.transactions.begin(TenancyScope()) as session:
        for marker, user_id, state in (
            (1, lost, DirectoryState.ACTIVE),
            (2, fresh, DirectoryState.CLAIMED),
            (3, written, DirectoryState.ACTIVE),
            (4, freed, DirectoryState.DELETED),
        ):
            session.add(
                DirectoryEntry(
                    email_hmac=bytes([marker]) * 32, user_id=user_id, state=state.value,
                )
            )  # fmt: skip
    async with db.transactions.begin(TenancyScope(written)) as session:
        session.add(User(id=written, email="w@example.com", full_name="W", language="en"))
    await run_slot.claimed.connection.execute(
        "UPDATE directory_entries SET updated_at = now() - interval '11 minutes' "
        "WHERE user_id <> %s",
        (fresh,),
    )
    registry = CollectorRegistry()

    counts = await DirectoryCheck(db.transactions, registry).run()

    assert counts == 1
    assert orphans(registry) == 1


async def test_a_fresh_entry_is_not_an_orphan_yet(db: DatabaseAccess) -> None:
    async with db.transactions.begin(TenancyScope()) as session:
        session.add(
            DirectoryEntry(
                email_hmac=bytes(32), user_id=new_id(), state=DirectoryState.ACTIVE.value,
            )
        )  # fmt: skip
    registry = CollectorRegistry()

    counts = await DirectoryCheck(db.transactions, registry).run()

    assert counts == 0
    assert orphans(registry) == 0
