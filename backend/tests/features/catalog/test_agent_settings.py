"""Leo changes the markup rules and the automation once per approved item (G1.4, Leo §8.4).

The change and the key that applies it once commit together: a repeat after a failure adds no
second rule and switches nothing back.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from prometheus_client import CollectorRegistry
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.bindings import WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.events import ActionItemExecuted
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.domain_event import DomainEvent
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.automation import Automation
from gorbusha.features.catalog.application.markup import Markup
from gorbusha.features.catalog.application.markup_rules import MarkupRuleDraft, MarkupRules
from gorbusha.features.catalog.channels.agent_settings import (
    AutomationChange,
    ChangeSettings,
    MarkupChange,
    SettingsChanged,
    settings_tool,
)
from tests.features.catalog.catalog_seats import QueuedTasks, action_items, catalog_outbox
from tests.features.catalog.test_market import seed_supplier
from tests.harness.database_access import DatabaseAccess

Settings = WriteTool[ChangeSettings, SettingsChanged]


class BrokenOutbox(EventOutbox):
    """The item's audit event cannot be written: the process dies between the two writes."""

    async def add(self, session: AsyncSession, event: DomainEvent) -> uuid.UUID:
        del session, event
        raise ConnectionError


def context(org: uuid.UUID) -> ToolContext:
    return ToolContext(
        TenancyScope(uuid.uuid4(), org), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=60)
    )


def tool_of(db: DatabaseAccess) -> Settings:
    return settings_tool(db.transactions, MarkupRules(catalog_outbox()), action_items())


async def planned_of(tool: Settings, change: ChangeSettings, call: ToolContext) -> PlannedEffect:
    planned = await tool.plan(change, call)
    assert isinstance(planned, PlannedEffect)
    return planned


async def test_a_repeat_of_an_item_adds_no_second_rule(db: DatabaseAccess) -> None:
    org = await seed_supplier(db, ())
    tool, call = tool_of(db), context(org)
    change = ChangeSettings(
        markup=MarkupChange(
            action="create", scope="category", target="phones", kind="percent", value=Decimal(12)
        )
    )
    planned = await planned_of(tool, change, call)

    card = await tool.preview(planned, call)
    first = await tool.execute(planned, call, "action-1:0")
    again = await tool.execute(planned, call, "action-1:0")

    assert card.params == {"action": "markup_create", "target": "phones"}
    assert first.output == again.output
    rules = await Markup(db.transactions, catalog_outbox()).rules(org)
    assert [(rule.scope, rule.target, rule.value) for rule in rules] == [
        ("category", "phones", Decimal(12))
    ]


async def test_a_failure_after_the_change_leaves_the_rule_as_it_was(
    db: DatabaseAccess,
) -> None:
    org = await seed_supplier(db, ())
    markup = Markup(db.transactions, catalog_outbox())
    rule = await markup.create_rule(org, MarkupRuleDraft("all", "all", "percent", Decimal(5)))
    call, tool = context(org), tool_of(db)
    ledger = EffectLedger(EffectKeyMetrics(CollectorRegistry()))
    failing = settings_tool(
        db.transactions,
        MarkupRules(catalog_outbox()),
        ActionItems(ledger, BrokenOutbox(EventTypes([ActionItemExecuted]))),
    )
    toggle = ChangeSettings(markup=MarkupChange(action="toggle", rule_id=rule.id))
    planned = await planned_of(tool, toggle, call)

    with pytest.raises(ConnectionError):
        await failing.execute(planned, call, "action-2:0")
    after_failure = await markup.rules(org)
    await tool.execute(planned, call, "action-2:0")
    after_repeat = await markup.rules(org)

    assert [found.active for found in after_failure] == [True]
    assert [found.active for found in after_repeat] == [False]


async def test_a_rule_is_changed_and_deleted(db: DatabaseAccess) -> None:
    org = await seed_supplier(db, ())
    markup = Markup(db.transactions, catalog_outbox())
    rule = await markup.create_rule(org, MarkupRuleDraft("all", "all", "percent", Decimal(5)))
    tool, call = tool_of(db), context(org)

    update = MarkupChange(action="update", rule_id=rule.id, value=Decimal(9))
    planned = await planned_of(tool, ChangeSettings(markup=update), call)
    changed = await tool.execute(planned, call, "action-3:0")
    updated = await markup.rules(org)
    delete = MarkupChange(action="delete", rule_id=rule.id)
    planned = await planned_of(tool, ChangeSettings(markup=delete), call)
    await tool.execute(planned, call, "action-4:0")

    assert changed.output == SettingsChanged(action="markup_update", rule_id=rule.id)
    assert [(found.value, found.active) for found in updated] == [(Decimal(9), True)]
    assert await markup.rules(org) == ()


async def test_the_automation_changes_only_what_was_named(db: DatabaseAccess) -> None:
    org = await seed_supplier(db, ())
    tool, call = tool_of(db), context(org)
    change = ChangeSettings(automation=AutomationChange(schedule="daily", threshold=7))

    done = await tool.execute(await planned_of(tool, change, call), call, "action-5:0")

    stored = await Automation(db.transactions, QueuedTasks()).settings(org)
    assert done.output == SettingsChanged(action="automation", rule_id=None)
    assert (stored.schedule, stored.threshold, stored.recalc) == ("daily", 7, True)


async def test_an_unfinished_change_and_a_foreign_rule_are_refused(db: DatabaseAccess) -> None:
    owner, stranger = await seed_supplier(db, ()), await seed_supplier(db, ())
    markup = Markup(db.transactions, catalog_outbox())
    rule = await markup.create_rule(owner, MarkupRuleDraft("all", "all", "percent", Decimal(5)))
    tool = tool_of(db)

    nothing = await tool.plan(ChangeSettings(), context(owner))
    nameless = await tool.plan(ChangeSettings(markup=MarkupChange(action="toggle")), context(owner))
    toggle = ChangeSettings(markup=MarkupChange(action="toggle", rule_id=rule.id))
    planned = await planned_of(tool, toggle, context(stranger))
    with pytest.raises(AppError, match="markup_rule_not_found"):
        await tool.execute(planned, context(stranger), "action-6:0")

    assert isinstance(nothing, ToolError)
    assert nothing.code is ToolErrorCode.INVALID_ARGUMENTS
    assert isinstance(nameless, ToolError)
    assert nameless.params == {"fields": "rule_id"}
    assert [found.active for found in await markup.rules(owner)] == [True]


def test_two_changes_in_one_call_are_refused_with_the_reason() -> None:
    with pytest.raises(ValidationError, match="either markup or automation, one per call"):
        ChangeSettings(
            markup=MarkupChange(action="toggle", rule_id=uuid.uuid4()),
            automation=AutomationChange(notify=True),
        )
