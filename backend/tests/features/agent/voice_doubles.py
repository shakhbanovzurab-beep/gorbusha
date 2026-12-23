"""The agent's voice turns over the action bench, a call's socket and a judge of spoken approval."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from prometheus_client import CollectorRegistry

from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.action_cards import ActionCards
from gorbusha.features.agent.application.action_decisions import ActionDecisions
from gorbusha.features.agent.application.threads import Threads
from gorbusha.features.agent.application.voice_approval import VoiceApproval
from gorbusha.features.agent.application.voice_talk import VoiceParts
from gorbusha.features.agent.application.voice_turns import AgentVoiceTurns
from gorbusha.features.agent.contracts.voice import (
    VOICE_APPROVAL_JUDGE,
    HeardPhrase,
    VoiceApprovalFacts,
)
from gorbusha.features.workspaces.contracts import (
    AccountFacts,
    AccountKind,
    AccountMembership,
    AccountStatus,
)
from tests.features.agent.action_bench import ActionBench

WAIT: Final = timedelta(seconds=3)


def phrase(text: str, began_at: datetime | None = None) -> HeardPhrase:
    """The person's phrase as the relay passes it: begun now, unless the test says when."""
    return HeardPhrase(text, began_at or datetime.now(UTC))


@dataclass
class Heard:
    """What a call told the conversation's socket: its steps, cards and voice approvals."""

    steps: list[tuple[str, str]] = field(default_factory=list)
    cards: list[UUID] = field(default_factory=list)
    approvals: list[UUID] = field(default_factory=list)
    navigations: list[str] = field(default_factory=list)
    client_actions: list[dict[str, object]] = field(default_factory=list)

    async def step(self, activity: str, status: str) -> None:
        """A step and its status."""
        self.steps.append((activity, status))

    async def proposed(self, action_id: UUID) -> None:
        """A card."""
        self.cards.append(action_id)

    async def decided(self, action_id: UUID) -> None:
        """A card approved by voice."""
        self.approvals.append(action_id)

    async def navigate(self, path: str) -> None:
        """A page Leo opened by voice."""
        self.navigations.append(path)

    async def client_action(self, action: Mapping[str, object]) -> None:
        """A dashboard or SQL-editor change Leo made by voice."""
        self.client_actions.append(dict(action))


@dataclass
class ApprovalJudge:
    """Decisions' `voice.approval` as a test sets it: one verdict for every phrase it hears,
    and whether an active version is in force."""

    verdict: bool | None = True
    active: bool = True
    heard: list[VoiceApprovalFacts] = field(default_factory=list)

    async def ready(self) -> bool:
        """Whether the test put an active version in force."""
        return self.active

    async def approved(self, facts: VoiceApprovalFacts) -> bool | None:
        """The verdict the test set."""
        self.heard.append(facts)
        return self.verdict


@dataclass
class Accounts:
    """A store account for workspace voice conversations."""

    name: str = "Sklad"

    async def account(self, session: object, org_id: UUID) -> AccountFacts:
        """The store of the workspace, whichever it is."""
        del session
        return AccountFacts(
            org_id=org_id, kind=AccountKind.STORE, status=AccountStatus.ACTIVE, name=self.name,
            legal_name=self.name, city="Moscow", address="", contact_name="", phone="",
            email="", since=None, plan_id=None, supplier=None, store=None,
        )  # fmt: skip

    async def memberships(self, session: object, user_id: UUID) -> tuple[AccountMembership, ...]:
        """No job title is needed for the account line."""
        del session, user_id
        return ()


def agent_voices(actions: ActionBench, judge: ApprovalJudge | None = None) -> AgentVoiceTurns:
    """The agent's voice turns over the bench, approving cards through its gateway; without a
    judge nothing is approved by voice."""
    turn = actions.turns
    transactions, ports = turn.db.transactions, turn.ports
    threads = Threads(transactions, (ports, EffectLedger(EffectKeyMetrics(CollectorRegistry()))))
    judges = PortDirectory()
    judges.install([VOICE_APPROVAL_JUDGE.bind(judge)] if judge is not None else [])
    decisions = ActionDecisions(transactions, actions.parts, wait=WAIT, judging=actions.judging)
    approval = VoiceApproval(transactions, judges, ActionCards(turn.catalog, ports), decisions)
    parts = turn.parts
    voice = (parts.routing, parts.tools, parts.outbox, approval, parts.context.memory)
    return AgentVoiceTurns(VoiceParts(transactions, ports, threads, *voice))
