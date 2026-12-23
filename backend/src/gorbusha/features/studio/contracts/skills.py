"""The skills a person installed, as studio's prompts use them; agent keeps the skills.

Agent stands above studio, so studio names both halves (ADR 0068 AG-D11, ADR 0119): agent
binds `SKILL_READER`, through which a prompt reads its skills, and calls `PROMPT_SKILLS` when
the person uninstalls one.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class InstalledSkill:
    """A skill the person installed, pinned to the commit it was read at."""

    id: UUID
    name: str
    description: str
    body: str
    repository: str
    path: str
    commit: str


class SkillReader(Protocol):
    """The person's installed skills, for studio's prompts (ADR 0068 AG-D11)."""

    async def skills(
        self, session: AsyncSession, user_id: UUID, ids: Collection[UUID]
    ) -> Mapping[UUID, InstalledSkill]:
        """The skills among `ids` the person installed; others are absent."""
        ...


class PromptSkills(Protocol):
    """The person's prompts as the owner of the skills sees them."""

    async def detach(self, session: AsyncSession, user_id: UUID, skill_id: UUID) -> int:
        """Take an uninstalled skill off every prompt of the person; how many it was on."""
        ...


SKILL_READER: Final = PortKey[SkillReader]("studio.skill_reader")
PROMPT_SKILLS: Final = PortKey[PromptSkills]("studio.prompt_skills")
