"""Rebuilding a run's request after a card decision or a clarifying answer."""

from dataclasses import dataclass, replace
from uuid import UUID

from gorbusha.core.agent_tools.context import Taint
from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.ai.requests import ChatMessage, ChatRequest
from gorbusha.features.agent.application.clarification_folding import fold_answer
from gorbusha.features.agent.application.egress_answers import EgressAnswers, kept_call
from gorbusha.features.agent.application.run_earlier import earlier_work
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_progress_snapshot import restore_progress
from gorbusha.features.agent.application.run_steps_types import RunState
from gorbusha.features.agent.application.run_work import EarlierWork
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.application.tool_read_back import ResultReader


@dataclass(frozen=True, slots=True)
class ResumedRequest:
    """The request a resumed run goes on with: its context, tools and earlier messages."""

    request: ChatRequest
    offer: TurnOffer
    labels: list[tuple[Provenance, str]]
    messages: tuple[ChatMessage, ...]


async def resume_after_action(parts: EngineParts, run: RunState, action_id: UUID) -> ResumedRequest:
    """After a card decision: the run's rounds before the card and the action note."""
    payload, sizes = run.payload, run.times.sizes
    labels: list[tuple[Provenance, str]] = []
    with parts.telemetry.context():
        async with parts.transactions.begin(payload.scope(), read_only=True) as session:
            request = await parts.context.request(session, payload, sizes, labels)
            offer = await parts.routing.offer(session, payload)
            earlier = await earlier_work(session, payload, action_id)
            kept = await kept_call(session, payload, action_id)
    await _restore(parts, run, earlier, offer)
    if kept is not None:
        tools = parts.tools
        reader = ResultReader((tools.pages, tools.sources, tools.bulkhead), (payload, run.work))
        answers = EgressAnswers((parts.transactions, reader), (payload, run.work, run.emitter))
        earlier = await answers.fold(earlier, offer, kept)
    run.buffer.restore(earlier.text)
    return ResumedRequest(request, offer, labels, earlier.messages)


async def resume_after_clarification(
    parts: EngineParts, run: RunState, clarification_id: UUID
) -> ResumedRequest:
    """After an answer: put it in the tool row, rebuild the request and continue the task."""
    payload, sizes = run.payload, run.times.sizes
    labels: list[tuple[Provenance, str]] = []
    with parts.telemetry.context():
        async with parts.transactions.begin(payload.scope()) as session:
            record = await fold_answer(session, payload, clarification_id)
            taint = Taint(record.taint)
            taint_sources = tuple(record.taint_sources)
        async with parts.transactions.begin(payload.scope(), read_only=True) as session:
            request = await parts.context.request(session, payload, sizes, labels)
            offer = await parts.routing.offer(session, payload)
            earlier = await earlier_work(session, payload)
    earlier = replace(earlier, taint=taint, taint_sources=taint_sources)
    await _restore(parts, run, earlier, offer)
    run.buffer.restore(earlier.text)
    return ResumedRequest(request, offer, labels, earlier.messages)


async def _restore(
    parts: EngineParts, run: RunState, earlier: EarlierWork, offer: TurnOffer
) -> None:
    """The toolsets, counters, progress and workspace sources of the run's earlier rounds."""
    offer.restore(earlier.routing)
    run.work.resume_from(earlier, offer)
    if earlier.progress is not None:
        run.work.progress = restore_progress(earlier.progress)
    if any(source.org_id is not None for source in earlier.sources):
        await parts.tools.sources.admit(run.work, run.payload, ())
