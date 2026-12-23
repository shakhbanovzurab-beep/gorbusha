"""Slot lifecycle of one run: claim, return to the prepared state, reference, final check."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from tests.harness.catalog import CatalogFingerprint, restore_prepared_state
from tests.harness.migration_log import MigrationLog
from tests.harness.settings import HarnessSettings
from tests.harness.slots import ClaimedSlot, claim_slot


@dataclass(frozen=True, slots=True)
class RunSlot:
    """The run's slot with its catalog reference and what the claim restored."""

    claimed: ClaimedSlot
    references: CatalogFingerprint
    restored: list[str]
    migrations: MigrationLog = field(default_factory=MigrationLog)

    async def catalog_changes(self) -> list[str]:
        """Differences from the reference; an empty list means the schema is intact."""
        current = await CatalogFingerprint.take(self.claimed.connection)
        return current.changes_since(self.references)

    def summary(self) -> list[str]:
        """Lines for the pytest summary: the slot number and what a crashed run had left."""
        lines = [f"слот тестовой базы: gorbusha_test_{self.claimed.number}"]
        lines.extend(f"восстановлено после упавшего прогона: {change}" for change in self.restored)
        return lines


async def open_run_slot(settings: HarnessSettings, numbers: Iterable[int]) -> RunSlot:
    """Claim a slot, return it to the prepared state and take its catalog reference."""
    return await prepare_run_slot(await claim_slot(settings, numbers))


async def prepare_run_slot(claimed: ClaimedSlot) -> RunSlot:
    """Return a claimed slot to the prepared state and take its catalog reference."""
    try:
        application_role = claimed.settings.database.application.user
        restored = await restore_prepared_state(claimed.connection, application_role)
        references = await CatalogFingerprint.take(claimed.connection)
    except BaseException:
        await claimed.release()
        raise
    return RunSlot(claimed=claimed, references=references, restored=restored)
