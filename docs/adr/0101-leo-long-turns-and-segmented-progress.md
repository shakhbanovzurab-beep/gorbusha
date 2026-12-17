# ADR 0101 — Leo long turns: durable segments, automatic continuation and parallel writes

- **Status:** accepted and implemented on 2026-12-16 by the owner's request: a long
  multi-step task must run to the end by itself, without asking the person to say "continue",
  and continue after a worker loss.
- **Context documents:** [Leo architecture](../design/leo/ARCHITECTURE.md) §5.1–§5.3,
  §8.3–§8.4, §10–§12; [ADR 0024](0024-leo-threads-in-the-home-database.md),
  [ADR 0025](0025-leo-action-gateway.md), [ADR 0068](0068-leo-agent-slice.md),
  [ADR 0098](0098-leo-operational-assistant.md).

## Context

Leo's turn was bounded by a 180 s deadline, ten model rounds and eight calls per round, and
every write was serialized behind one lock. A real store task — reorganizing every product
category and moving all goods — therefore stopped halfway with `turn_deadline` or the round
limit, needed another "continue", and could not finish even when the model had batched the
work correctly. A worker that died mid-turn was closed as `process_lost`, losing all progress
of the current run. Parallel reversible changes were serialized even when their targets were
disjoint, while tools that changed many rows in one call were already batched.

## Decision

1. **A run is one logical turn carried by bounded worker segments.** Each `agent` worker task
   owns a soft budget of 120 s and a hard budget of 300 s; before the next model round past
   the soft budget it hands the same run, stream, lease and fleet count to `agent.continue_run`.
   The next task claims the run through one conditional update of `agent_run_progress.segment`,
   so duplicate hand-offs, duplicate queue deliveries and the minute's lost-run sweep have
   exactly one winner. The segment task deadline is 10 minutes; a round that has started runs
   to its own timeout without being cut by the segment boundary.
2. **Progress is durable in PostgreSQL and written with the effect it describes.** A new
   personal, row-isolated table `agent_run_progress` holds the admitted `TurnPayload` terms,
   the current segment, an optional resumed card action and a JSON checkpoint. The checkpoint
   keeps references and metadata only: answer usage and served models, steps, numbered
   sources, cards, artifacts, determinism terms, remembered recall block, tool-call
   fingerprints, accumulated times and the round boundary text. Conversation content remains
   authoritative in `agent_messages`: a completed tool round's rows and the cleared pending
   checkpoint commit in one transaction (`application/run_journal.py`). The progress row is
   created with the run, deleted in the same transaction as every end or card pause, and
   erased/exported with the person's data.
3. **Automatic continuation and recovery need no user command.** A model answer with tool
   calls is checkpointed as pending before its tools run. If the worker dies, the sweep finds
   the progress row and queues the next segment instead of failing the run; the next worker
   restores work and context, resumes that pending round without asking the model again, and
   reuses every auto action by its stable origin key. A run without progress (an older run or
   one lost before admission wrote it) is still failed `process_lost`. A card's epilogue is
   stored as resumed progress and continues across segments in the same run; `record_end`
   adds its rounds, calls, tokens and time to the paused run's row and moves the answer after
   the server note. Stop requests and superseding turns are honoured between and within
   segments.
4. **The model is told to finish long work.** The policy (`leo-policy@2026-12-16.2`) asks Leo
   to split a large task into stages, continue from stage to stage automatically without
   asking for "continue", batch only independent reads and reversible changes in one round,
   and make one call that waits for a card at a time; the soft round reminder says the same.
   The hard safety ceiling rises from 10 to 100 rounds (200 for "Think longer"); ten is no
   longer a turn stop. The policy digest and the scripted evaluation cost baseline are
   recorded for the new prompt.
5. **Independent writes run in parallel; dependent writes keep the model's order.** Reads and
   untainted egress calls stay parallel under the database bulkhead. Writes go through the
   Action Gateway in `WriteRound`: card proposals are prepared one at a time in model order,
   preserving the one-card rule; reversible changes Leo may make itself (`approved_via = auto`)
   are scheduled by `write_schedule` up to four at once under the same bulkhead. Each write
   carries stable conflict keys derived from its namespace, space and exact targets (goods,
   categories, SKUs, rows); overlapping keys form dependencies and run in call order, while
   disjoint keys run concurrently. Answers, steps, cards and `action.updated` events are
   controlled per call and returned in call order; no result is dropped.
6. **Retries are idempotent at every boundary.** A pending round's tool calls carry a stable
   origin key `turn:{run_id}:{round}:{call_index}`; the unique action key makes a retried
   proposal find its stored action instead of creating a second card or change. Auto actions
   store their slice output on the item, recover an `executing` item under the gateway's
   per-item idempotency ledger (`ActionItems.once`, key `action:index`), and return the
   stored outcome after a crash; the gateway's as-most-once semantics for approved cards and
   irreversible writes are unchanged. A refused or failed call releases its dedupe
   fingerprint, and a successful read is released when a write invalidates its toolset or
   when a card decision resumes the run, so the model can retry a refused call and re-read
   changed data; successful writes keep their fingerprints so they never repeat. Model
   rounds keep their existing transient retry.
7. **Observability and compatibility.** New counters
   `gorbusha_agent_segment_handoffs_total{reason}` and
   `gorbusha_agent_segment_continuations_total{outcome}` show hand-offs and claimed
   continuations; hand-offs and recoveries log ids, segment and reason only. The HTTP SSE
   protocol, `Last-Event-ID`, run ids, cards and existing `agent.run_turn`, `agent.run_action`
   and `agent.resume_run` task names are unchanged; the new task is `agent.continue_run`.
8. **Per-call deadline and repeated failures** (amended 2026-12-17 after a long turn whose
   tools all began returning timeout once 180 s had passed from admission). The 180 s deadline
   belongs to each model or tool call and starts when that call starts, not when the turn was
   admitted; a long segmented turn keeps running its tools after 180 s. A tool that fails twice
   in a row in the same run (timeout, unavailable, rate limit or failure) is refused before it
   runs again, with a registered message telling the model not to retry it; a successful call
   resets the streak.

## Alternatives considered

- **One long task with a large deadline.** A single task cannot survive a deploy (the agent
  worker's container grace is 200 s), holds a worker slot without a safe hand-off point, and
  loses all progress on a process kill. Segments keep the same run and stream while each task
  stays bounded.
- **Re-run the turn from the beginning after a worker loss.** Would redo model calls, cards
  and writes, duplicate side effects or require the person to retry; rejected because the
  person's request must finish from where it stopped.
- **Serialize all reversible writes.** Simple, but a large inventory task would spend its time
  in independent updates that touch disjoint goods; target-key scheduling keeps conflict
  safety without serializing independent work.
- **Store full checkpoints in Valkey only.** Valkey is derived in-flight state; a worker loss
  or restart could drop the progress. The DB row is authoritative until the run ends and is
  erased with the account.

## Consequences

- A tool-round turn now writes seven hot-path transactions (two in the API and five in the
  worker: context, segment claim, pending checkpoint, round rows with checkpoint, and the end
  that deletes progress) instead of four; measured 48-turn load stays inside its latency,
  pickup and log budgets. A turn that answers without tools writes two fewer.
- `agent_run_progress` adds transient personal rows, covered by user RLS, the sweep role's
  read grant, account export/erasure and a migration downgrade. Its checkpoint is bounded at
  2 MB and holds no prompt, no tool result text and no wrapper token.
- A run's hard round ceiling is now 100 (200 thinking longer); reaching it still ends with a
  tool-less final round. Model/provider spend limits remain the real cost guard.
- Parallel auto writes respect per-target order, but unrelated writes can interleave their
  `action.updated` events; the model still receives answers in the calls' order.
