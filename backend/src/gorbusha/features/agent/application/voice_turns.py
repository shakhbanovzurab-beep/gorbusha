"""Leo's voice conversations on the agent's threads (ADR 0070, LV-D4…LV-D6).
A conversation opens on the person's thread of a space, or on a new one, after the same checks
as a text turn: the thread is theirs and in that space, and voice mode is switched on in
Settings > Leo. The voice model gets the instruction in English with the answer language, and
every allowed toolset whole from the same routing, without a page's restriction or loading
toolsets later: a session is fixed at its start, so nothing may be left out. It also gets what
a text turn knows — the person, company, system map, memory, the moment and page, the thread's
summary and newest messages (`voice_context`) — so it goes on from the chat. A tool call runs
through the same round as a text turn's — reads with their sources, reversible changes at once,
other changes as cards — and each exchange is recorded as a run of channel `voice`. The voice
keeps every result it read for the whole conversation, so the run's taint does too: a card or a
call out after someone else's text gets the same warning as in a text turn. A card is approved
by voice only in a conversation that opened while a judge could find a yes; after a second
reply that is not a clear yes, Leo sends the card to the screen. An operator has no voice."""

from collections.abc import Callable
from datetime import UTC, datetime
from http import HTTPStatus

from gorbusha.core.agent_tools.context import Taint
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.agent.application.memory_context import memory_switches
from gorbusha.features.agent.application.preferences import preferences_of
from gorbusha.features.agent.application.studio_context import voice_layers
from gorbusha.features.agent.application.token_admission import standard_tokens
from gorbusha.features.agent.application.turn_task import DeterminismTerms, TurnPayload
from gorbusha.features.agent.application.voice_context import voice_context
from gorbusha.features.agent.application.voice_talk import VoiceParts, VoiceTalk
from gorbusha.features.agent.contracts.voice import VoiceStart
from gorbusha.features.agent.domain.determinism import DEFAULT_MAX_TOKENS, TEMPERATURE, seed_of
from gorbusha.features.agent.domain.operator import is_operator
from gorbusha.features.agent.domain.preferences import AUTO, Switch, answer_language
from gorbusha.features.agent.domain.threads import ScopeKind, ThreadScope
from gorbusha.features.agent.infrastructure.person_records import AgentSettingsRecord
from gorbusha.features.agent.infrastructure.voice_prompts import voice_instruction
from gorbusha.features.identity.contracts import CONSENT_READER, Principal


class AgentVoiceTurns:
    """Opens voice conversations (agent's `VOICE_TURNS`)."""

    def __init__(
        self, parts: VoiceParts, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._parts = parts
        self._clock = clock

    async def open(self, principal: Principal, start: VoiceStart) -> VoiceTalk:
        """A conversation on the named thread or a new one, after a text turn's checks."""
        if is_operator(principal.user_id):
            raise AppError("voice_not_available", HTTPStatus.FORBIDDEN)
        scope = (
            ThreadScope(ScopeKind.WORKSPACE, org_id=start.workspace_id)
            if start.workspace_id is not None
            else ThreadScope(ScopeKind.PERSONAL)
        )
        parts = self._parts
        async with parts.transactions.begin(principal.scope(), read_only=True) as session:
            if start.thread_id is not None:
                thread = await parts.threads.visible_thread(
                    session, principal.user_id, start.thread_id
                )
                if (thread.scope_kind, thread.org_id) != (scope.kind.value, scope.org_id):
                    raise AppError("thread_not_found", HTTPStatus.NOT_FOUND)
            consent = await parts.ports.get(CONSENT_READER).cross_border(session, principal.user_id)
            preferences = preferences_of(await session.get(AgentSettingsRecord, principal.user_id))
            memory = await memory_switches(parts.ports, session, principal.user_id)
            studio = await voice_layers(parts.ports, session, principal.user_id)
        if not preferences.switched_on(Switch.VOICE_MODE):
            raise AppError("voice_mode_off", HTTPStatus.FORBIDDEN)
        route = (await standard_tokens(parts.ports, principal)).value
        thread_id = start.thread_id
        if thread_id is None:
            thread_id = (await parts.threads.create(principal, scope, f"voice:{new_id()}")).id
        language = answer_language(preferences, start.locale)
        determinism = DeterminismTerms(
            temperature=TEMPERATURE,
            max_tokens=DEFAULT_MAX_TOKENS,
            seed=seed_of(
                "leo-voice", thread_id, scope.kind.value, scope.org_id, start.path, language
            ),
        )
        terms = TurnPayload(
            user_id=principal.user_id, org_id=scope.org_id,
            run_id=new_id(), thread_id=thread_id, started_at=self._clock(),
            question_id=new_id(), reply_id=new_id(), language=language,
            length=preferences.response_length, cross_border_consent=consent, token_route=route,
            path=start.path,
            switches_on=(*(s.value for s in Switch if preferences.switched_on(s)), *memory),
            determinism=determinism,
        )  # fmt: skip
        async with parts.transactions.begin(principal.scope(), read_only=True) as session:
            # Голос не может догрузить набор позже: берём все доступные целиком.
            offer = await parts.routing.offer(session, terms, cap=None)
            known = await voice_context((parts.ports, parts.memory), session, terms)
        own = voice_instruction(language, fixed=preferences.response_language != AUTO,
                               length=preferences.response_length)  # fmt: skip
        instruction = "\n\n".join(part for part in (own, studio, known.text) if part)
        talk = VoiceTalk(parts, principal, terms, offer, instruction, self._clock)
        # Факт, сохранённый без подтверждения, заражает разговор с начала, как текстовый ход.
        labels = tuple(dict.fromkeys(provenance.value for provenance, _ in known.tainting))
        talk.taint = (Taint.EXTERNAL if labels else Taint.NONE, labels)
        talk.by_voice = await parts.approval.ready()
        return talk
