"""An uninstalled skill leaves the person's prompts in studio.

The delivery's transaction runs in the person's scope; studio takes the skill off every
prompt through its port, and the delivery mark written beside it makes a redelivered event
change nothing more. A prompt keeps its other skills in their order. The consumer keeps the
name it had when studio held it: a renamed consumer would apply recent events again.
"""

from datetime import timedelta
from typing import Any, Final

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.subscriptions import EventSubscription, ReceivedEvent
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.agent.contracts.events import SkillRemoved
from gorbusha.features.studio.contracts.skills import PROMPT_SKILLS

DEADLINE: Final = timedelta(seconds=30)
log = structlog.stdlib.get_logger(__name__)


def skill_removal(ports: PortDirectory) -> EventSubscription[Any]:
    """Agent's consumer of its own removal, answered in studio."""

    async def detach(session: AsyncSession, received: ReceivedEvent[SkillRemoved]) -> None:
        event = received.event
        prompts = await ports.get(PROMPT_SKILLS).detach(session, event.user_id, event.skill_id)
        log.info("Навык снят с промтов", skill_id=str(event.skill_id), prompts=prompts)

    return EventSubscription(
        consumer="studio.skill_detach",
        event=SkillRemoved,
        queue=TaskQueue.DEFAULT,
        deadline=DEADLINE,
        handle=detach,
    )
