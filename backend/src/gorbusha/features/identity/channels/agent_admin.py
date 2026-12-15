"""The administrator's Leo finds people and blocks or returns them (ADR 0098 LO-D6).

`oversight.people` finds a person by address or by words of their name, with their account —
the id every other operator tool takes. Blocking a person ends every session of theirs and
refuses their sign-in until they are returned; both are the admin panel's own operations, so
each waits for the operator's approval on a card naming the person, and lands in the admin's
audit log with its reason code as the panel's do.
"""

from datetime import datetime, timedelta
from typing import Annotated, Final
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import operator_only, operator_wording
from gorbusha.core.agent_tools.previews import PreviewWording
from gorbusha.core.agent_tools.results import ToolResult
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.operator_writes import Act, Describe, OperatorWrite, Planned
from gorbusha.core.pagination.page import PageRequest
from gorbusha.features.identity.application.account_states import AccountStates
from gorbusha.features.identity.application.admin_users import AdminUsers, UserSummary
from gorbusha.features.identity.domain.account_actions import AccountAction

REASON: Final = r"^[a-z0-9_.:-]{1,64}$"


class FindPeople(BaseModel):
    model_config = {"extra": "forbid"}

    query: str = Field(
        min_length=1, max_length=200, description="An email address, or words of a name."
    )
    limit: int = Field(default=20, ge=1, le=50, description="How many people to return.")


class PersonOut(BaseModel):
    id: UUID = Field(description="The person; other operator tools take it as person_id.")
    name: str = Field(description="Full name.")
    email: str = Field(description="Sign-in address.")
    state: str = Field(description="active, blocked or another state of the person.")
    account_id: UUID | None = Field(description="Their company's account.")
    account_kind: str | None = Field(description="supplier or store.")
    account_name: str | None = Field(description="The company's name.")
    account_status: str | None = Field(description="The account's status.")
    created_at: datetime = Field(description="When they registered.")
    last_login_at: datetime | None = Field(description="Their last sign-in.")


class PeopleOut(BaseModel):
    people: list[PersonOut] = Field(description="The people found.")


class PersonAct(BaseModel):
    model_config = {"extra": "forbid"}

    person_id: UUID = Field(description="The person, as oversight.people names them.")
    reason_code: Annotated[str, Field(pattern=REASON)] = Field(
        description="Why, as a short code for the audit log, e.g. fraud or spam."
    )


class PersonState(BaseModel):
    person_id: UUID = Field(description="The person.")
    action: str = Field(description="block or unblock, as done.")


PEOPLE: Final = ToolSpec(
    name="oversight.people", toolset="oversight",
    description=(
        "Find people on the platform by email or by words of their name: their id, state, "
        "last sign-in and company account."
    ),
    input=FindPeople, output=PeopleOut, effect=ToolEffect.READ, result_budget=3_000,
    timeout=timedelta(seconds=15), step_detail="query", operator=True, mcp=False,
)  # fmt: skip
BLOCK_WORDING: Final = operator_wording("agent.admin.block_person", {
    "en": "Block a person", "ru": "Заблокировать человека", "de": "Person sperren",
    "fr": "Bloquer une personne", "es": "Bloquear a una persona", "it": "Blocca una persona",
    "pt-BR": "Bloquear uma pessoa", "nl": "Persoon blokkeren", "tr": "Kişiyi engelle",
    "ar": "حظر شخص", "hi": "व्यक्ति को ब्लॉक करें", "id": "Blokir orang", "ja": "ユーザーをブロック",
    "ko": "사용자 차단", "vi": "Chặn người dùng", "zh-Hant": "封鎖使用者",
})  # fmt: skip
UNBLOCK_WORDING: Final = operator_wording("agent.admin.unblock_person", {
    "en": "Return a person", "ru": "Вернуть доступ человеку", "de": "Person entsperren",
    "fr": "Débloquer une personne", "es": "Desbloquear a una persona",
    "it": "Sblocca una persona", "pt-BR": "Desbloquear uma pessoa", "nl": "Persoon deblokkeren",
    "tr": "Kişinin engelini kaldır", "ar": "إلغاء حظر شخص", "hi": "व्यक्ति को अनब्लॉक करें",
    "id": "Buka blokir orang", "ja": "ユーザーのブロックを解除", "ko": "사용자 차단 해제",
    "vi": "Bỏ chặn người dùng", "zh-Hant": "解除封鎖使用者",
})  # fmt: skip


def _person_write(
    name: str, description: str, wording: PreviewWording
) -> ToolSpec[PersonAct, PersonState]:
    return ToolSpec(
        name=name, toolset="moderation", description=description, input=PersonAct,
        output=PersonState, effect=ToolEffect.WRITE, reversibility=Reversibility.COMPENSABLE,
        result_budget=300, timeout=timedelta(seconds=30), previews=(wording,),
        operator=True, mcp=False,
    )  # fmt: skip


BLOCK_PERSON: Final = _person_write(
    "admin.block_person",
    "Block a person: every session of theirs ends and sign-in is refused until they are "
    "returned. Waits for the operator's approval.",
    BLOCK_WORDING,
)
UNBLOCK_PERSON: Final = _person_write(
    "admin.unblock_person",
    "Return a blocked person: they can sign in again. Waits for the operator's approval.",
    UNBLOCK_WORDING,
)
ADMIN_PEOPLE_TOOLS: Final = (PEOPLE, BLOCK_PERSON, UNBLOCK_PERSON)


def _person(found: UserSummary) -> PersonOut:
    account = found.account
    return PersonOut(
        id=found.id, name=found.display_name or found.full_name, email=found.email,
        state=found.state.value, account_id=None if account is None else account.account_id,
        account_kind=None if account is None else account.kind.value,
        account_name=None if account is None else account.name,
        account_status=None if account is None else account.status.value,
        created_at=found.created_at, last_login_at=found.last_login_at,
    )  # fmt: skip


class _People:
    def __init__(self, users: AdminUsers, states: AccountStates) -> None:
        self._users, self._states = users, states

    async def find(self, arguments: FindPeople, context: ToolContext) -> ToolResult[PeopleOut]:
        del context
        query = arguments.query.strip()
        if "@" in query:
            page = await self._users.by_email(query)
        else:
            page = await self._users.by_name(query, PageRequest(arguments.limit))
        return ToolResult(PeopleOut(people=[_person(item) for item in page.items]))

    def steps(self, action: AccountAction) -> tuple[Describe[PersonAct], Act[PersonState]]:
        async def describe(arguments: PersonAct) -> Planned:
            card = await self._users.card(arguments.person_id)
            name = card.summary.display_name or card.summary.full_name
            return Planned(
                (str(arguments.person_id),), f"{name} ({card.summary.email})",
                arguments.reason_code,
                {"person_id": str(arguments.person_id), "reason": arguments.reason_code},
            )  # fmt: skip

        async def act(data: dict[str, JsonValue]) -> PersonState:
            person_id = UUID(str(data["person_id"]))
            await self._states.apply(person_id, action, str(data["reason"]))
            return PersonState(person_id=person_id, action=action.value)

        return describe, act


def admin_people_tools(
    users: AdminUsers, states: AccountStates, ledger: tuple[Transactions, ActionItems]
) -> tuple[AgentTool, ...]:
    """The operator's search of people and its block and unblock on cards."""
    people = _People(users, states)
    block = OperatorWrite(BLOCK_PERSON, people.steps(AccountAction.BLOCK), ledger)
    unblock = OperatorWrite(UNBLOCK_PERSON, people.steps(AccountAction.UNBLOCK), ledger)
    return ReadTool(PEOPLE, operator_only(people.find)), block.tool(), unblock.tool()
