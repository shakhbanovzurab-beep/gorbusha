"""The administrator's Leo blocks and returns an account on a card (ADR 0098 LO-D6).

The plan names the company on the card; approved, the block freezes the account with the
panel's audit row, and a repeat of the same item changes nothing more. A person's call, an
unknown account and a plan's execution by anyone but the operator are refused.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from gorbusha.core.agent_tools.bindings import WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import PLATFORM_OPERATOR_ID
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.channels.agent_admin import AccountAct, admin_account_tools
from tests.features.catalog.catalog_seats import action_items
from tests.features.workspaces.test_admin_accounts import seed, service, status_of
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


def tools(db: DatabaseAccess) -> tuple[WriteTool[Any, Any], ...]:
    bound = admin_account_tools(db.transactions, service(db), action_items())
    return tuple(tool for tool in bound if isinstance(tool, WriteTool))


def context_of(user: uuid.UUID) -> ToolContext:
    return ToolContext(TenancyScope(user), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=60))


async def test_the_operator_blocks_and_returns_an_account_once_per_item(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    _, org = await seed(db)
    block, unblock = tools(db)
    operator = context_of(PLATFORM_OPERATOR_ID)

    planned = await block.plan(AccountAct(account_id=org, reason_code="fraud"), operator)
    assert isinstance(planned, PlannedEffect)
    card = await block.preview(planned, operator)
    done = await block.execute(planned, operator, "action-1:0")
    again = await block.execute(planned, operator, "action-1:0")
    frozen = await status_of(run_slot.claimed.connection, org)
    returned = await unblock.plan(AccountAct(account_id=org, reason_code="appeal"), operator)
    assert isinstance(returned, PlannedEffect)
    await unblock.execute(returned, operator, "action-2:0")
    active = await status_of(run_slot.claimed.connection, org)

    assert card.key == "agent.admin.block_account"
    assert (card.params["subject"], card.params["details"]) == ("Account (supplier)", "fraud")
    assert done.output is not None
    assert again.output == done.output
    assert (frozen, active) == ("frozen", "active")
    blocks = await fetch_value(
        run_slot.claimed.connection,
        "SELECT count(*) FROM org_audit_events WHERE org_id = %s AND action = 'account_blocked'",
        (org,),
    )
    assert blocks == 1


async def test_a_person_and_an_unknown_account_are_refused(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    _, org = await seed(db)
    block, _ = tools(db)
    operator = context_of(PLATFORM_OPERATOR_ID)
    planned = await block.plan(AccountAct(account_id=org, reason_code="fraud"), operator)
    assert isinstance(planned, PlannedEffect)

    person = await block.plan(AccountAct(account_id=org, reason_code="fraud"), context_of(org))
    smuggled = await block.execute(planned, context_of(uuid.uuid4()), "action-3:0")
    unknown = await block.plan(AccountAct(account_id=uuid.uuid4(), reason_code="x"), operator)

    assert isinstance(person, ToolError)
    assert person.code is ToolErrorCode.FORBIDDEN
    assert smuggled.error is not None
    assert smuggled.error.code is ToolErrorCode.FORBIDDEN
    assert isinstance(unknown, ToolError)
    assert unknown.code is ToolErrorCode.NOT_FOUND
    assert await status_of(run_slot.claimed.connection, org) == "active"
