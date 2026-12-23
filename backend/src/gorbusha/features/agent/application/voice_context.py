"""What Leo's voice knows when a conversation opens: the text turn's person, company, map,
memory and conversation (Leo §2.2 L-1, §7.3; one agent in two modes).

A Live session is told everything once, in its instruction. It gets what a text turn's head
holds — who the person is, the company and its side of the market, their time zone, the
Gorbusha system map, memory's block under its keyed boundary, the thread's summary as the
conversation's record, the current moment and page — and the thread's newest messages, which
a text turn sends as messages and a voice instruction can only quote: they go in as the
conversation's record, wrapped under a boundary of this conversation. So the voice goes on
from the chat, and the chat from the voice, whose exchanges are written to the same thread. A
fact memory saved without the person's confirmation raises the conversation's taint, as it
raises a text turn's.
"""

import secrets
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.context_parts import (
    UTC_ZONE,
    cap,
    person_of,
    zone_info,
)
from gorbusha.features.agent.application.memory_context import MemoryContext
from gorbusha.features.agent.application.profile_segment import account_of
from gorbusha.features.agent.application.run_context import summary_text
from gorbusha.features.agent.application.thread_window import recent_messages
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.context import (
    clean_name,
    clean_path,
    now_line,
    page_line,
    profile_core,
)
from gorbusha.features.agent.domain.wrapper import BOUNDARY_BYTES, Label, boundary, wrap
from gorbusha.features.agent.infrastructure.system_map import SYSTEM_MAP
from gorbusha.features.agent.infrastructure.thread_records import AgentThreadRecord
from gorbusha.features.agent.infrastructure.voice_prompts import CONVERSATION, SPEAKERS
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER


@dataclass(frozen=True, slots=True)
class VoiceContext:
    """The block after the voice instruction, and the wrapped pieces that raise the taint."""

    text: str
    tainting: tuple[tuple[Provenance, str], ...]


async def voice_context(
    parts: tuple[PortDirectory, MemoryContext], session: AsyncSession, payload: TurnPayload
) -> VoiceContext:
    """The person, company, map, memory, moment and conversation so far, read as the person."""
    ports, memory = parts
    user_id = person_of(payload)
    profile = await ports.get(ACCOUNT_PROFILE_READER).profile(session, user_id)
    who = clean_name(profile.display_name) if profile is not None else ""
    zone = profile.timezone if profile is not None and profile.timezone else UTC_ZONE
    account = await account_of(ports, session, payload)
    person = profile_core(who, zone, "", account)
    moment = now_line(payload.started_at.astimezone(zone_info(zone)), zone)
    path = clean_path(payload.path)
    where = page_line(path) if path is not None else ""
    remembered = await memory.profile(session, payload)
    thread = await session.scalar(
        select(AgentThreadRecord).where(
            AgentThreadRecord.id == payload.thread_id, AgentThreadRecord.user_id == user_id
        )
    )
    summary = conversation = ""
    if thread is not None:
        summary = summary_text(thread, memory.stable_boundary)
        token = boundary(secrets.token_bytes(BOUNDARY_BYTES))
        said = await recent_messages(session, thread, (cap(6), memory.stable_boundary))
        record = "\n".join(f"{SPEAKERS[each.role]}: {each.text}" for each in said)
        if record:
            conversation = CONVERSATION.format(record=wrap(record, Label.conversation(), token))
    text = "\n\n".join(
        part
        for part in (person, SYSTEM_MAP, remembered.text, summary, conversation, moment, where)
        if part
    )
    return VoiceContext(text, remembered.tainting)
