"""`gorbusha secrets renew`: its exit code says whether the old key may be removed (ADR 0127)."""

from pathlib import Path
from typing import Final

from cryptography.fernet import Fernet
from pydantic import SecretStr

from gorbusha.composition.metadata import application_metadata
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.crypto.sealed_columns import sealed_tables
from tests.composition.role_process import run_command
from tests.composition.sealed_rows import seed, stored
from tests.harness.database_access import DatabaseAccess
from tests.harness.process_environ import slot_environ
from tests.harness.run_slot import RunSlot
from tests.harness.settings import HarnessSettings

COMMAND: Final = ["secrets", "renew"]
TABLES: Final = sealed_tables(application_metadata().sorted_tables)
OLD, NEW = (Fernet.generate_key().decode() for _ in range(2))


async def test_the_old_key_may_go_only_after_a_complete_pass(
    run_slot: RunSlot, harness_settings: HarnessSettings, db: DatabaseAccess, tmp_path: Path
) -> None:
    del db
    connection = run_slot.claimed.connection
    await seed(connection, TABLES, FernetKeyRing(SecretStr(OLD)).encrypt)
    without_old = slot_environ(run_slot, harness_settings, FERNET_KEY=NEW)
    with_old = {**without_old, "FERNET_KEYS_PREVIOUS": OLD}

    too_early, _ = await run_command(COMMAND, without_old, tmp_path / "early.log")
    renewed, lines = await run_command(COMMAND, with_old, tmp_path / "renewed.log")
    after, _ = await run_command(COMMAND, without_old, tmp_path / "after.log")

    assert (too_early, renewed, after) == (1, 0, 0)
    active = FernetKeyRing(SecretStr(NEW))
    kept = await stored(connection, TABLES)
    assert {active.decrypt(value) for value in kept.values()} == set(kept)
    # Ни ключ, ни секрет в журнал не попадают.
    written = str(lines)
    assert not [text for text in (OLD, NEW, *kept) if text in written]


async def test_without_a_key_nothing_starts(
    run_slot: RunSlot, harness_settings: HarnessSettings, tmp_path: Path
) -> None:
    environ = slot_environ(run_slot, harness_settings, FERNET_KEY="")

    code, lines = await run_command(COMMAND, environ, tmp_path / "keyless.log")

    assert code == 1
    assert any(line["message"] == "Перешифровка не начата: FERNET_KEY не задан" for line in lines)
