"""Leo's `catalog.settings`: a markup rule or the catalogue automation, changed on approval.

The change, the key that applies it once and its audit event are fixed by one transaction:
a repeat after a failure never adds a rule twice nor switches one back.
"""

from datetime import timedelta
from decimal import Decimal
from http import HTTPStatus
from typing import Final, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.bindings import WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.catalog.application.automation import AutomationPatch, change_automation
from gorbusha.features.catalog.application.markup_rules import (
    MarkupRuleDraft,
    MarkupRulePatch,
    MarkupRules,
)
from gorbusha.features.catalog.channels.agent_account import Strict
from gorbusha.features.catalog.channels.agent_settings_previews import SETTINGS


class MarkupChange(Strict):
    action: Literal["create", "update", "toggle", "delete"] = Field(
        description="What to do with the markup rule."
    )
    rule_id: UUID | None = Field(default=None, description="The rule, for update/toggle/delete.")
    scope: Literal["all", "category", "vendor", "product"] | None = Field(
        default=None, description="Where the rule applies."
    )
    target: str | None = Field(default=None, max_length=200, description="Its target.")
    kind: Literal["percent", "fixed"] | None = Field(
        default=None, description="A share of the purchase price or a fixed sum."
    )
    value: Decimal | None = Field(default=None, ge=0, description="The markup's value.")
    active: bool | None = Field(default=None, description="Whether it applies.")
    priority: int | None = Field(default=None, ge=0, description="Higher wins in one scope.")


class AutomationChange(Strict):
    schedule: Literal["off", "hourly", "daily", "weekly"] | None = Field(
        default=None, description="When the catalogue recalculates."
    )
    recalc: bool | None = Field(default=None, description="Recalculate prices automatically.")
    new_items: bool | None = Field(default=None, description="Include new items.")
    notify: bool | None = Field(default=None, description="Notify about changes.")
    threshold: int | None = Field(default=None, ge=0, le=100, description="Notification threshold.")
    notify_new_vendors: bool | None = Field(default=None, description="Notify about new suppliers.")


class ChangeSettings(Strict):
    markup: MarkupChange | None = Field(default=None, description="A markup rule change.")
    automation: AutomationChange | None = Field(default=None, description="Automation settings.")

    @model_validator(mode="after")
    def _one_change(self) -> Self:
        """One card approves one change: a second one would be dropped unseen."""
        if self.markup is not None and self.automation is not None:
            message = "give either markup or automation, one per call"
            raise ValueError(message)
        return self


class SettingsChanged(BaseModel):
    action: str = Field(description="What changed.")
    rule_id: UUID | None = Field(description="The rule touched, when there is one.")


SETTINGS_WRITE: Final = ToolSpec(
    name="catalog.settings",
    toolset="catalog",
    description=(
        "Change the markup rules or the catalogue automation. Use catalog.query first to read "
        "markup_rules and catalog_automation; the market's prices follow the change."
    ),
    input=ChangeSettings,
    output=SettingsChanged,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=("catalog",),
    result_budget=600,
    timeout=timedelta(seconds=15),
    previews=(SETTINGS,),
)


def _markup_plan(change: MarkupChange, org: UUID) -> PlannedEffect | ToolError:
    """A markup rule change frozen with its rule or its target."""
    if change.action in {"update", "toggle", "delete"} and change.rule_id is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "rule_id"})
    if change.action == "create" and (
        change.scope is None or change.target is None or change.kind is None or change.value is None
    ):
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "scope"})
    data: dict[str, JsonValue] = {
        "kind": "markup",
        "markup": change.model_dump(mode="json"),
        "action": f"markup_{change.action}",
        "target": change.target,
    }
    return PlannedEffect((str(change.rule_id or "markup"),), data, org_id=org)


def _automation_plan(change: AutomationChange, org: UUID) -> PlannedEffect:
    """The automation settings frozen as one change."""
    data = {
        "kind": "automation",
        "automation": change.model_dump(mode="json"),
        "action": "automation",
        "target": None,
    }
    return PlannedEffect(("automation",), data, org_id=org)


async def _plan(arguments: ChangeSettings, context: ToolContext) -> PlannedEffect | ToolError:
    """The settings change frozen into a markup or automation effect."""
    org = context.scope.org_id
    if org is None:
        return ToolError(ToolErrorCode.FORBIDDEN)
    if arguments.markup is not None:
        return _markup_plan(arguments.markup, org)
    if arguments.automation is not None:
        return _automation_plan(arguments.automation, org)
    return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "markup"})


async def _preview(planned: PlannedEffect, context: ToolContext) -> Preview:
    """The action and target shown on the approval card."""
    del context
    data = dict(planned.data)
    raw_target = data.get("target")
    return Preview(
        SETTINGS.key,
        {
            "action": str(data.get("action")),
            "target": raw_target if isinstance(raw_target, str) else None,
        },
    )


async def _automation(
    session: AsyncSession, org: UUID, change: AutomationChange
) -> SettingsChanged:
    """The automation settings the plan froze, written."""
    patch = AutomationPatch(
        schedule=change.schedule,
        recalc=change.recalc,
        new_items=change.new_items,
        notify=change.notify,
        threshold=change.threshold,
        notify_new_vendors=change.notify_new_vendors,
    )
    await change_automation(session, org, patch)
    return SettingsChanged(action="automation", rule_id=None)


async def _markup(
    session: AsyncSession, org: UUID, change: MarkupChange, rules: MarkupRules
) -> SettingsChanged:
    """The markup rule change the plan froze, written with the rebuild it announces."""
    if change.action == "create":
        made = await rules.create(
            session,
            org,
            MarkupRuleDraft(
                scope=change.scope or "all",
                target=change.target or "all",
                kind=change.kind or "percent",
                value=change.value or Decimal(0),
                active=True if change.active is None else change.active,
                priority=change.priority or 0,
            ),
        )
        return SettingsChanged(action="markup_create", rule_id=made.id)
    if change.rule_id is None:
        raise AppError("markup_rule_not_found", HTTPStatus.NOT_FOUND)
    if change.action == "toggle":
        await rules.toggle(session, org, change.rule_id)
    elif change.action == "delete":
        await rules.delete(session, org, change.rule_id)
    else:
        patch = MarkupRulePatch(
            scope=change.scope,
            target=change.target,
            kind=change.kind,
            value=change.value,
            active=change.active,
            priority=change.priority,
        )
        await rules.update(session, org, change.rule_id, patch)
    return SettingsChanged(action=f"markup_{change.action}", rule_id=change.rule_id)


def settings_tool(
    transactions: Transactions, rules: MarkupRules, items: ActionItems
) -> WriteTool[ChangeSettings, SettingsChanged]:
    """The bound settings write: markup rules and catalogue automation."""

    async def execute(
        planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[SettingsChanged]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        data = dict(planned.data)
        action = str(data["action"])
        async with transactions.begin(context.scope) as session:

            async def effect() -> SettingsChanged:
                if action == "automation":
                    frozen = AutomationChange.model_validate(data.get("automation"))
                    return await _automation(session, org, frozen)
                change = MarkupChange.model_validate(data.get("markup"))
                return await _markup(session, org, change, rules)

            outcome = await items.once(
                session, (key, f"catalog.{action}", 1), SettingsChanged, effect
            )
        return ToolResult(outcome)

    return WriteTool(SETTINGS_WRITE, _plan, _preview, execute)
