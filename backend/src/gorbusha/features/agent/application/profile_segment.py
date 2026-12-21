"""Segment 4 of a Leo turn's head: the person, their company and its side of the market, their
zone, the answer's terms, memory and their own words about themselves (Leo §7.3, studio ST-D7:
≤ 3 200 tokens with the context; ADR 0098 LO-D3)."""

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.context_parts import UTC_ZONE, person_of
from gorbusha.features.agent.application.memory_context import MemoryContext
from gorbusha.features.agent.application.studio_context import personal_context
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.context import account_line, profile_core
from gorbusha.features.agent.domain.memory_text import MemoryBlock
from gorbusha.features.agent.infrastructure.prompts import turn_instructions
from gorbusha.features.agent.infrastructure.system_map import SYSTEM_MAP
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.workspaces.contracts import ACCOUNT_READER


async def profile_segment(
    parts: tuple[PortDirectory, MemoryContext], session: AsyncSession, payload: TurnPayload
) -> tuple[str, str, MemoryBlock]:
    """Segment 4's text, the person's zone, and what memory put in it."""
    ports, memory = parts
    user_id = person_of(payload)
    profile = await ports.get(ACCOUNT_PROFILE_READER).profile(session, user_id)
    zone = profile.timezone if profile is not None and profile.timezone else UTC_ZONE
    core = profile_core(
        profile.display_name if profile is not None else "",
        zone,
        turn_instructions(payload.language, payload.length),
        await account_of(ports, session, payload),
    )
    remembered = await memory.profile(session, payload)
    own = await personal_context(ports, session, user_id)
    return (
        "\n".join(part for part in (core, SYSTEM_MAP, remembered.text, own) if part),
        zone,
        remembered,
    )


async def account_of(
    ports: PortDirectory, session: AsyncSession, payload: TurnPayload
) -> str | None:
    """The thread's company, its side and the person's job there; None outside a company."""
    if payload.org_id is None:
        return None
    reader = ports.get(ACCOUNT_READER)
    facts = await reader.account(session, payload.org_id)
    if facts is None:
        return None
    memberships = await reader.memberships(session, person_of(payload))
    title = next((m.job_title.value for m in memberships if m.org_id == payload.org_id), None)
    return account_line(facts.name, facts.kind.value, title)
