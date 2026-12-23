"""The person's prompts for the owner of the skills: `PROMPT_SKILLS` (ADR 0119)."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.studio.infrastructure.prompt_store import detach_skill


class PersonPromptSkills:
    """Takes an uninstalled skill off the prompts, in the caller's transaction."""

    async def detach(self, session: AsyncSession, user_id: UUID, skill_id: UUID) -> int:
        """Take an uninstalled skill off every prompt of the person; how many it was on."""
        return await detach_skill(session, user_id, skill_id)
