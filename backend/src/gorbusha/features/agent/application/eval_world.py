"""The world an evaluated turn runs in: a made-up person and what the scenario shows (AG-D8).

Every scenario runs for a new person who exists only for that run: the other slices' ports the
turn reads are answered here, by the scenario — a plan with every capability and tokens to
spare, a profile in the run's language, no workspaces, memory on with nothing pinned, and the
page's meeting, task, board or file as the scenario describes it. The person's rows are erased
after the run through the slices' own erasure handlers, so the eval leaves nothing behind.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any, Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortBinding
from gorbusha.features.agent.application.eval_memory import EvalMemory
from gorbusha.features.agent.application.eval_records import EvalFiles, EvalMeetings, EvalTasks
from gorbusha.features.agent.application.eval_stage import EvalStage
from gorbusha.features.agent.application.eval_studio import EvalStudio, StudioWords
from gorbusha.features.agent.contracts.memory import PROFILE_FACTS
from gorbusha.features.billing.contracts import (
    ENTITLEMENTS,
    TOKEN_ALLOWANCE,
    Audience,
    Capability,
    EntitlementSnapshot,
    EntitlementSource,
    ModelTier,
    PlanLimits,
    TokenDecision,
    TokenRoute,
)
from gorbusha.features.files.contracts import FILE_READER
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    CONSENT_READER,
    AccountProfile,
)
from gorbusha.features.notes.contracts import MEETING_READER
from gorbusha.features.studio.contracts import PROMPT_RESOLVER
from gorbusha.features.tasks.contracts import BOARD_READER, TASK_READER
from gorbusha.features.workspaces.contracts import (
    MEMBERSHIP_READER,
    WORKSPACE_READER,
    ActiveMembership,
    WorkspaceFacts,
)

PERSON_NAME: Final = "Anna Petrova"
TIME_ZONE: Final = "Europe/Berlin"


class EvalTerms:
    """A plan with every capability, tokens within the allowance, consent given."""

    async def decision(self, user_id: UUID, tier: ModelTier) -> TokenDecision:
        """Within the allowance."""
        del user_id, tier
        return TokenDecision(TokenRoute.WITHIN_ALLOWANCE)

    async def snapshot(self, user_id: UUID) -> EntitlementSnapshot:
        """Every capability, no limit."""
        return EntitlementSnapshot(
            user_id=user_id, plan_slug="eval", plan_name="Evaluation",
            audience=Audience.INDIVIDUAL, paid=True, in_grace=False, paid_until=None,
            limits=PlanLimits(None, None, None), capabilities=frozenset(Capability),
            source=EntitlementSource.PERSONAL, workspace_id=None, version=1,
        )  # fmt: skip

    async def cross_border(self, session: AsyncSession, user_id: UUID) -> bool:
        """Consent given."""
        del session, user_id
        return True

    async def improve_models(self, session: AsyncSession, user_id: UUID) -> bool:
        """The world's person never shares a turn: an eval makes no case."""
        del session, user_id
        return False


@dataclass(frozen=True, slots=True)
class EvalPeople:
    """The person's profile in the run's language."""

    stage: EvalStage

    async def profile(self, session: AsyncSession, user_id: UUID) -> AccountProfile | None:
        """A fixed name and zone; the run's language."""
        del session
        staged = self.stage.of(user_id)
        return AccountProfile(PERSON_NAME, staged.language if staged else "en", TIME_ZONE)

    async def names(self, session: AsyncSession, user_ids: Collection[UUID]) -> Mapping[UUID, str]:
        """Everyone has the same name here."""
        del session
        return dict.fromkeys(user_ids, PERSON_NAME)


class EvalSpaces:
    """No workspaces: the person works in Personal only."""

    async def active(self, session: AsyncSession, user_id: UUID) -> tuple[ActiveMembership, ...]:
        """None."""
        del session, user_id
        return ()

    async def has_memberships(self, session: AsyncSession, user_id: UUID) -> bool:
        """None."""
        del session, user_id
        return False

    async def members(
        self, session: AsyncSession, org_id: UUID, user_ids: Collection[UUID]
    ) -> Mapping[UUID, ActiveMembership]:
        """None."""
        del session, org_id, user_ids
        return {}

    async def projects(
        self, session: AsyncSession, org_id: UUID, project_ids: Collection[UUID]
    ) -> frozenset[UUID]:
        """None."""
        del session, org_id, project_ids
        return frozenset()

    async def workspaces(
        self, session: AsyncSession, org_ids: Collection[UUID]
    ) -> Mapping[UUID, WorkspaceFacts]:
        """None."""
        del session, org_ids
        return {}


def world_bindings(stage: EvalStage, words: StudioWords) -> tuple[PortBinding[Any], ...]:
    """Every port an evaluated turn reads, bound to the scenario's world and the run's words."""
    terms, tasks, spaces = EvalTerms(), EvalTasks(stage), EvalSpaces()
    return (
        PROMPT_RESOLVER.bind(EvalStudio(stage, words)),
        TOKEN_ALLOWANCE.bind(terms),
        ENTITLEMENTS.bind(terms),
        CONSENT_READER.bind(terms),
        ACCOUNT_PROFILE_READER.bind(EvalPeople(stage)),
        MEETING_READER.bind(EvalMeetings(stage)),
        TASK_READER.bind(tasks),
        BOARD_READER.bind(tasks),
        FILE_READER.bind(EvalFiles(stage)),
        MEMBERSHIP_READER.bind(spaces),
        WORKSPACE_READER.bind(spaces),
        PROFILE_FACTS.bind(EvalMemory()),
    )
