"""The evaluation's runner over the slot's database and Valkey (agent step 8).

The runner is the one `gorbusha agent eval` builds: the slices' real tool specs answered by the
scenarios, the made-up people erased by agent's and core's handlers after each run.
"""

from collections.abc import AsyncIterator
from typing import Any

import pytest_asyncio
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.composition.features import FEATURES
from gorbusha.core.agent_tools.spec import ToolSpec
from gorbusha.core.email.account_data import CoreAccountData
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.features.agent.application.account_data import AgentAccountData
from gorbusha.features.agent.application.eval_model import SCRIPTED_ROUTE
from gorbusha.features.agent.application.eval_runner import EvalRunner, EvalServices
from gorbusha.features.agent.application.eval_stage import answered_specs
from gorbusha.features.agent.channels.agent_tools import core_tools
from gorbusha.features.agent.module import AGENT
from tests.harness.database_access import DatabaseAccess
from tests.support.unused_objects import UNUSED_OBJECTS


def slice_specs() -> tuple[ToolSpec[Any, Any], ...]:
    """Every tool a scenario answers: the slices' and the agent's own but core's."""
    return answered_specs(FEATURES)


def eval_services(db: DatabaseAccess, valkey: Redis) -> EvalServices:
    """What the runner works with over the slot."""
    registry = CollectorRegistry()
    return EvalServices(
        transactions=db.transactions,
        objects=UNUSED_OBJECTS,
        valkey=valkey,
        effects=EffectLedger(EffectKeyMetrics(registry)),
        limiter=RateLimiter(valkey, KeyValueMetrics(registry)),
        outbox=EventOutbox(EventTypes([*AGENT.events])),
        erasers=(AgentAccountData(db.transactions, valkey), CoreAccountData(db.transactions)),
        specs=slice_specs(),
        core_tools=core_tools,
    )


@pytest_asyncio.fixture
async def eval_runner(db: DatabaseAccess, valkey: Redis) -> AsyncIterator[EvalRunner]:
    """The runner, present in the fleet as an agent worker."""
    runner = EvalRunner(eval_services(db, valkey), SCRIPTED_ROUTE)
    async with runner.serving():
        yield runner
