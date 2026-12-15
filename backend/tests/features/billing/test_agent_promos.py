"""The administrator's Leo issues and switches promo codes on cards (ADR 0098 LO-D6).

A new code is planned with its terms on the card and created once — a repeat of the item makes
no second code; switched off, it stays in the catalogue, disabled. A code that breaks a rule is
refused when planned, and a person may plan nothing.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from gorbusha.core.agent_tools.bindings import WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import PLATFORM_OPERATOR_ID
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.billing.application.promo_codes import PromoCodes
from gorbusha.features.billing.channels.agent_promos import CreatePromo, SwitchPromo, promo_tools
from tests.doubles.business_calendar import MOSCOW
from tests.features.billing.catalogue_bench import TODAY, CatalogueBench
from tests.features.catalog.catalog_seats import action_items
from tests.harness.database_access import DatabaseAccess


def context_of(user: uuid.UUID) -> ToolContext:
    return ToolContext(TenancyScope(user), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30))


async def test_the_operator_creates_a_code_once_and_switches_it_off(
    db: DatabaseAccess, catalogue: CatalogueBench
) -> None:
    del catalogue
    codes = PromoCodes(db.transactions, clock=lambda: TODAY, business=MOSCOW)
    create, switch = (
        tool for tool in promo_tools(codes, (db.transactions, action_items()))
        if isinstance(tool, WriteTool)
    )  # fmt: skip
    operator = context_of(PLATFORM_OPERATOR_ID)
    wanted = CreatePromo(code="winter25", percent_off=25, max_redemptions=100)

    planned = await create.plan(wanted, operator)
    assert isinstance(planned, PlannedEffect)
    card = await create.preview(planned, operator)
    made = await create.execute(planned, operator, "action-1:0")
    again = await create.execute(planned, operator, "action-1:0")
    assert made.output is not None
    off = await switch.plan(SwitchPromo(promo_id=made.output.promo_id, active=False), operator)
    assert isinstance(off, PlannedEffect)
    switched = await switch.execute(off, operator, "action-2:0")
    listed = await codes.codes()

    assert (card.params["subject"], card.params["details"]) == ("WINTER25", "-25%, ≤ 100")
    assert again.output == made.output
    assert switched.output is not None
    assert switched.output.active is False
    assert [(c.promo.code, c.promo.active) for c in listed] == [("WINTER25", False)]


async def test_a_broken_code_and_a_person_are_refused(
    db: DatabaseAccess, catalogue: CatalogueBench
) -> None:
    del catalogue
    codes = PromoCodes(db.transactions, clock=lambda: TODAY, business=MOSCOW)
    create: WriteTool[Any, Any] = next(
        tool for tool in promo_tools(codes, (db.transactions, action_items()))
        if isinstance(tool, WriteTool)
    )  # fmt: skip

    broken = await create.plan(
        CreatePromo(code="bad code!", percent_off=10), context_of(PLATFORM_OPERATOR_ID)
    )
    person = await create.plan(CreatePromo(code="FREE", percent_off=10), context_of(uuid.uuid4()))

    assert isinstance(broken, ToolError)
    assert broken.code is ToolErrorCode.INVALID_ARGUMENTS
    assert isinstance(person, ToolError)
    assert person.code is ToolErrorCode.FORBIDDEN
    assert await codes.codes() == []
