"""An earlier message as the model reads it again in a turn's history (Leo §7.3, step 5b).

A server note in its registered words, a question with its attachments' notes, an answer with
what its numbers stood for — kinds and ids, so a follow-up can name the same things, never
their titles' foreign text.
"""

from collections.abc import Callable
from typing import Any, Final

from gorbusha.features.agent.application.attachment_notes import attachments_block
from gorbusha.features.agent.domain.threads import MessageRole
from gorbusha.features.agent.infrastructure.prompts import SOURCES_NOTE

# Сколько источников прошлого ответа называется в контексте: остальные — за пределами окна.
NOTED_SOURCES: Final = 10


def said(
    role: str,
    text: str,
    digest: dict[str, Any] | None,
    sources: list[dict[str, Any]],
    boundary_of: Callable[[str], str],
) -> str:
    """A message as the model reads it again: a server note in its registered words, a question
    with its attachments' notes, an answer with what its numbers stood for. The notes'
    boundary comes from `boundary_of`: in a thread's history it stays the same while the text
    does, so the provider's prefix cache keeps every earlier message."""
    if role == MessageRole.SERVER.value:
        return server_note(digest)
    if role == MessageRole.USER.value:
        attached = attachments_block(digest, boundary_of)
        return text if attached is None else f"{text}\n\n{attached}"
    return with_sources(text, sources)


def server_note(digest: dict[str, Any] | None) -> str:
    """What the server wrote into the thread, in its registered words: a card's decision."""
    note = (digest or {}).get("text")
    return note if isinstance(note, str) else ""


def with_sources(text: str, sources: list[dict[str, Any]]) -> str:
    """An earlier answer with what its numbers stood for: kinds and ids, so a follow-up can
    name the same things, never their titles' foreign text."""
    if not sources:
        return text
    listed = "; ".join(
        f"[{n}] {source.get('kind')} {source.get('id')}"
        for n, source in enumerate(sources[:NOTED_SOURCES], start=1)
    )
    return f"{text}\n\n{SOURCES_NOTE.format(sources=listed)}"
