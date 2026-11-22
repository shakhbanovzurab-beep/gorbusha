"""Manual recalculation settings and run history (G1.7)."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.features.catalog.application.automation import Automation, AutomationPatch
from gorbusha.features.catalog.application.tasks import RecomputePayload
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


class Tasks:
    def __init__(self) -> None:
        self.payloads: list[RecomputePayload] = []

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        assert task.name == "catalog.recompute_listings"
        assert isinstance(payload, RecomputePayload)
        self.payloads.append(payload)
        return "task-1"


async def seed(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID]:
    user, org = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"auto-{org.hex[:8]}",
                name="Auto",
                kind="supplier",
                created_by=user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=org,
                user_id=user,
                role="owner",
                job_title="head",
            )
        )
    return user, org


async def test_settings_default_update_and_auto_update_refusal(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    _, org = await seed(homes)
    automation = Automation(homes.transactions, Tasks())

    defaults = await automation.settings(Home.RU, org)
    assert (defaults.auto_update, defaults.schedule, defaults.threshold) == (False, "off", 0)

    changed = await automation.update(
        Home.RU,
        org,
        AutomationPatch(schedule="daily", notify=True, threshold=20, recalc=False),
    )
    assert (changed.schedule, changed.notify, changed.threshold, changed.recalc) == (
        "daily",
        True,
        20,
        False,
    )

    with pytest.raises(AppError) as raised:
        await automation.update(Home.RU, org, AutomationPatch(auto_update=True))
    assert raised.value.code == "auto_update_unavailable"


async def test_a_manual_run_is_queued_and_recorded(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org = await seed(homes)
    tasks = Tasks()
    automation = Automation(homes.transactions, tasks)

    first = await automation.run(Home.RU, org, user)
    second = await automation.run(Home.RU, org, user)

    assert first.ok
    assert len(tasks.payloads) == 2
    assert tasks.payloads[0].markup_scope == "all"
    history = await automation.runs(Home.RU, org)
    assert [run.id for run in history] == [second.id, first.id]
