# ADR 0103 — Leo long-turn context compaction and overflow recovery

- **Status:** accepted and implemented on 2026-12-19 by the owner's request: a long multi-step
  turn must not stop with `model_context_exceeded` while it can continue inside the configured
  context budget.
- **Amended by:** [ADR 0122](0122-leo-s-turn-survives-a-broken-answer-and-a-long-talk.md): a round whose
  answer broke is asked again too.
- **Context documents:** [Leo architecture](../design/leo/ARCHITECTURE.md) §5.1–§5.3, §7.3,
  §7.4, §8.3, §11.1; [ADR 0031](0031-leo-context-budget-and-compaction.md),
  [ADR 0101](0101-leo-long-turns-and-segmented-progress.md),
  [ADR 0102](0102-leo-system-map-bulk-actions-and-clarifications.md).

## Context

The first round of a Leo turn obeyed the eight segment caps, and completed turns were compacted
in the background by the thread-care task. Inside one turn, however, every tool round adds a
model message, its calls and every tool answer to the request; the canonical rows accumulate in
`agent_messages` and are restored whole after a segment hand-off, a card resume and a
clarification resume. Under `AI_MAX_CONTEXT_TOKENS` (32 000 by default) enough rounds eventually
exceeded the input cap (`INPUT_TOO_LARGE`) or the provider refused the request as longer than
the model accepts (`CONTEXT_LENGTH_EXCEEDED`). Both mapped to `RunFailure.MODEL_CONTEXT_EXCEEDED`
and ended the turn, losing the remaining stages of a task that was still making progress.

## Decision

1. **Every model call is fitted to the turn's configured input budget.** Before a round is
   sent, `run_context_window.fit_context` estimates the full request with the agent's
   conservative UTF-8 estimate: messages, images, tool calls and tool schemas. Once the request
   reaches 95 % of `AI_MAX_CONTEXT_TOKENS`, the request sent to the model is compacted while
   the canonical conversation stays untouched in memory and in `agent_messages`. The same
   history deterministically yields the same compacted request on another worker segment.
2. **Old rounds become a deterministic progress note.** Atomic units — one assistant message
   with its tool answers, or a server note — are folded oldest first. The note records each
   call's tool, clipped arguments, outcome, the `result_ref` of its full result and a short
   excerpt; assistant texts and server notes stay in order. Excerpts preserve the original
   untrusted wrapper label and boundary, so folding does not strip provenance or weaken
   injection protection. If the budget is tight, excerpts go first, then the oldest entries;
   the newest progress and references survive.
3. **Nothing is lost: full results stay readable.** A folded or shrunk tool result that did
   not already have a `result_ref` is stored whole through `ResultPages.keep_many` before the
   note or compressed result names it. The reference map is keyed by call and content hash and
   kept in the checkpoint (`RunWork.result_refs`), so later segments and retries reuse the
   same row instead of storing duplicates. `core.read_result` pages any earlier result whole,
   re-checking its spaces and wrapping it with the producing tool's label. A folded
   `core.read_result` call keeps the original `result_ref` from its arguments instead of
   storing the page again, so paging cannot grow a chain of page references.
4. **Old rounds fold before the newest result is touched.** The fitter folds the oldest atomic
   rounds into the progress note first as long as another unit remains; the newest round stays
   verbatim until it alone does not fit the budget. Only then does a kept recent result shrink
   in place to a smaller digest with `truncated: true`, its `result_ref`, a note and any
   sources, wrapped as before; its call id and assistant tool-call pairing remain valid.
   Whenever compaction folds or shrinks a read result out of the request, its exact-call
   fingerprint is released (`RunWork.release_call_ids`), so the model can re-read data that
   left its context instead of receiving a misleading `duplicate_call` refusal. Write
   fingerprints stay reserved, and a write still releases reads of its invalidated toolset.
   The released call ids travel in the checkpoint (`RunWork.read_call_ids`).
5. **Provider overflow retries instead of failing.** `steps_model_fit.answer_with_context`
   catches `CONTEXT_LENGTH_EXCEEDED` and `INPUT_TOO_LARGE` before any answer text was streamed
   and retries the same round under a fresh effect key (`:compact1`…`:compact4`) with
   progressively stricter targets: 72 %, 58 %, 45 % and 35 % of the ceiling, also bounded by
   70 %, 55 %, 40 % and 30 % of the request that just failed. Each stage keeps fewer units
   verbatim (one, then none), shortens arguments and excerpts, and shrinks recent results
   further; only in forced stages does it trim the oldest thread history from the request and
   keep the system head, the question and the tools. A minimal progress note is preserved when
   the remaining runtime is larger than the floor. A context failure after text has started
   is not retried; the already streamed answer ends as before.
6. **The policy tells Leo to continue from the progress note.** `leo-policy@2026-12-19.1`
   treats a compressed earlier part as Leo's own completed work, points it to
   `core.read_result` for a `result_ref`, and forbids restarting the task or asking the person
   to start a new chat. Decomposition and stage continuation remain the policy of ADR 0101.
7. **Observability and compatibility.** Compaction logs `Leo: контекст хода сжат` with the
   stage, counts and token estimates only — never text, arguments or result contents. No HTTP,
   SSE or task contract changes; the `agent_run_progress` checkpoint gains a small map of
   result references, still well under its 2 MB bound. Token estimates in this path are
   conservative and include tool schemas, which the core input cap's spend estimate does not
   count.

## Alternatives considered

- **Compact only after the turn.** Too late: the failing turn has already ended, and the next
  turn still cannot see the lost work. Thread-level compaction remains for between-turn history.
- **Drop the oldest rounds.** Cheap, but loses the task's decomposition, decisions and result
  references; the model repeats work or invents facts. Keeping a structured note with refs
  preserves both continuity and retrievability.
- **Call a model to summarise inside the turn.** Adds latency, cost and another failure path on
  the hot path; a deterministic structured record with lossless references serves the same
  purpose and is reproducible across segments and tests.
- **Retry the same request once.** Fails again whenever the request itself is over the limit;
  progressive compaction gives each retry a real chance to fit.

## Consequences

- A long turn's request stays within the configured input ceiling; context overflow from tool
  rounds is compacted proactively and provider refusals recover through up to four stages while
  preserving result references. `model_context_exceeded` remains only for a request whose fixed
  head and question cannot fit or for a failure after text already streamed.
- Compaction stores small results once when they are first folded; normal short turns make no
  extra writes and see byte-identical requests. Requests on long turns become smaller and
  cache-friendly: the stable head and question are preserved, while the runtime tail is
  deterministically rebuilt.
- Tests cover wrapped excerpts, budgeted notes, proactive compaction with `core.read_result`
  recovery, keeping the newest result whole while old rounds fold, releasing folded reads for
  a fresh call (including `core.read_result` pages), long batched turns finishing under
  compaction, provider overflow retry under a compressed request, and compaction across
  segment hand-offs without duplicate result rows.
