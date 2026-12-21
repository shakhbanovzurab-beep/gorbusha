"""Rebuilding a run's request after a card decision or a clarifying answer."""

from dataclasses import replace
from typing import TYPE_CHECKING
from uuid import UUID

from gorbusha.core.agent_tools.context import Taint
from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.features.agent.application.clarification_folding import fold_answer
from gorbusha.features.agent.application.egress_answers import EgressAnswers, kept_call
from gorbusha.features.agent.application.run_earlier import earlier_work
from gorbusha.features.agent.application.run_progress_snapshot import restore_progress
from gorbusha.features.agent.application.tool_read_back import ResultReader

if TYPE_CHECKING:
    from gorbusha.features.agent.application.run_steps import RunSteps


async def resume_after_action(steps: RunSteps, action_id: UUID) -> None:
    """After a card decision: the run's rounds before the card and the action note."""
    run = steps._run
    payload, sizes, work = run.payload, run.times.sizes, run.work
    labels: list[tuple[Provenance, str]] = []
    with steps._parts.telemetry.context():
        async with steps._parts.transactions.begin(payload.scope(), read_only=True) as session:
            request = await steps._parts.context.request(session, payload, sizes, labels)
            offer = await steps._parts.routing.offer(session, payload)
            earlier = await earlier_work(session, payload, action_id)
            kept = await kept_call(session, payload, action_id)
    offer.restore(earlier.routing)
    work.resume_from(earlier, offer)
    if earlier.progress is not None:
        work.progress = restore_progress(earlier.progress)
    if any(source.org_id is not None for source in earlier.sources):
        await steps._parts.tools.sources.admit(work, payload, ())
    if kept is not None:
        answers = EgressAnswers(
            (
                steps._parts.transactions,
                ResultReader(
                    (
                        steps._parts.tools.pages,
                        steps._parts.tools.sources,
                        steps._parts.tools.bulkhead,
                    ),
                    (run.payload, run.work),
                ),
            ),
            (run.payload, run.work, run.emitter),
        )
        earlier = await answers.fold(earlier, offer, kept)
    run.buffer.restore(earlier.text)
    steps._recalled = None
    steps._attach(request, offer, labels, earlier.messages, manifest=False)


async def resume_after_clarification(steps: RunSteps, clarification_id: UUID) -> None:
    """After an answer: put it in the tool row, rebuild the request and continue the task."""
    run = steps._run
    payload, sizes, work = run.payload, run.times.sizes, run.work
    labels: list[tuple[Provenance, str]] = []
    with steps._parts.telemetry.context():
        async with steps._parts.transactions.begin(payload.scope()) as session:
            record = await fold_answer(session, payload, clarification_id)
            taint = Taint(record.taint)
            taint_sources = tuple(record.taint_sources)
        async with steps._parts.transactions.begin(payload.scope(), read_only=True) as session:
            request = await steps._parts.context.request(session, payload, sizes, labels)
            offer = await steps._parts.routing.offer(session, payload)
            earlier = await earlier_work(session, payload)
    offer.restore(earlier.routing)
    earlier = replace(earlier, taint=taint, taint_sources=taint_sources)
    work.resume_from(earlier, offer)
    if earlier.progress is not None:
        work.progress = restore_progress(earlier.progress)
    if any(source.org_id is not None for source in earlier.sources):
        await steps._parts.tools.sources.admit(work, payload, ())
    run.buffer.restore(earlier.text)
    steps._recalled = None
    steps._attach(request, offer, labels, earlier.messages, manifest=False)
