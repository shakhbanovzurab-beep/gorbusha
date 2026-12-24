# ADR 0102 — Leo's system map, bulk actions and clarifying questions

- **Status:** accepted and implemented on 2026-12-16 by the owner's request: Leo must know
  Gorbusha's structure, perform a batch as one operation with one card and ask the person
  before guessing an ambiguous target.
- **Context documents:** [Leo architecture](../design/leo/ARCHITECTURE.md) §5.3, §7.3,
  §8.2–§8.4, §13.2; [ADR 0025](0025-leo-action-gateway.md),
  [ADR 0068](0068-leo-agent-slice.md), [ADR 0098](0098-leo-operational-assistant.md),
  [ADR 0101](0101-leo-long-turns-and-segmented-progress.md).

## Context

A person asking Leo to delete all product categories saw it search meetings, tasks, boards,
files and memory because it had no map of which section owns which entity and toolset. A
quantity of categories could also require one approval card per category, while an ambiguous
term such as "categories" could mean the store's own categories in My products or the
supplier catalogue's product categories.

## Decision

1. **A versioned system map sits in the stable head of the context.** It names the cabinet
   sections, their entities, their owning toolsets and key tools, says that the owning toolset
   comes before any general search, and names ambiguous terms with the rule to ask before
   reading or changing anything. The map is English model-facing text compiled from curated
   areas in `domain/system_map_areas.py` and `infrastructure/system_map.py`; a coverage test
   binds its toolsets and key tools to the composition, and unknown catalog toolsets are
   appended at runtime. When a turn has a cabinet surface, routing offers its toolsets and
   the thread's own toolsets whole, not the reads of every unrelated slice: the model loads
   another toolset explicitly only when the task needs it.
2. **A bulk write is one planned effect with a typed per-object report.** `core.agent_tools.bulk`
   defines `BulkResult`/`BulkItemResult` (requested, succeeded, failed and one result per key,
   with a code and small detail). A slice's write tool accepts a list of objects, plans the
   whole list as one `PlannedEffect`, shows one card with its count, total and composition,
   and executes once after one approval. `inventory.delete_category` accepts `names` up to 200
   categories (keeping the single `name` form): its plan freezes the unique goods count and
   covered descendants, its execution deletes inside the gateway's transaction with per-object
   outcomes, and the action ends `partially_succeeded` when some objects failed. The gateway's
   idempotency key, audit and partial outcome rules are unchanged; a bulk result is reported to
   Leo in the action note and the detailed output remains on the action item.
   `inventory.remove` keeps up to 50 selected row ids and adds `all: true`: its plan freezes
   every good currently in «Мои товары», shows one card with the count (no 50-item batches or
   repeated cards), deletes manual items and hides bought goods in one bulk transaction while
   their order history stays. The effect-key ledger stays a small reference (at most 8 KB): for
   a `BulkResult` it keeps the counts and as many results as fit, failures first, while the
   action item keeps the whole per-object report; a replay still returns a valid result and a
   69- or 200-category batch no longer trips the ledger's size constraint.
3. **Clarification is a first-class pause of the same run.** `core.ask_user` takes a short
   question and 2–5 concrete options. A valid call stores an `agent_clarifications` row
   (personal RLS, one-hour expiry) and pauses the run: the stream emits
   `clarification.requested` with the question and options, then `run.paused` with
   `clarification_id`. The person reads and answers it through
   `GET/POST /v1/agent/clarifications/{id}`; one conditional update stores the answer and
   enqueues `agent.resume_clarification`, which takes the same run and frame back, replaces the
   `ask_user` tool answer with the person's answer, restores taint and counts, and lets the
   model continue the original task in the same stream. A new turn supersedes an unanswered
   question and closes the paused run; deleting a thread deletes its questions with it.
4. **The model's policy names the map, bulk arrays and clarification.** The policy
   (`leo-policy@2026-12-16.3`) tells Leo to use the owning toolset from the map, pass a whole
   list in one call when a tool takes one, ask `core.ask_user` with concrete options for an
   ambiguous or incomplete target, and never scan unrelated toolsets. The tool-schema cap rises
   from 4 000 to 4 500 tokens to keep the core clarification schema available beside the
   existing tools, and the scripted cost baseline is recorded for the new head.

## Alternatives considered

- **A separate universal search over every module.** It adds another model round and still
  does not tell which entity owns the request; the map and own-toolset routing are direct.
- **One action item per category.** It produces one card per category unless the gateway is
  changed to render a batch card; a single planned bulk effect keeps one card, one approval and
  one idempotency key while returning detail per object.
- **A text-only question from Leo.** It cannot reliably pause the same run, preserve the
  answer as the tool result and continue without a new turn; the durable table and answer
  endpoint keep the original task's context.

## Consequences

- `agent_clarifications` adds one personal table (migration `c2a4b6d8e0f1`), which is included in
  account export/erasure; `agent_run_progress` gains `resumed_clarification_id`.
- A page turn's tool menu is narrower by default; a needed toolset outside the page is one
  `core.load_toolset` round away.
- The bulk result's per-object detail lives on the action item; the model reads the counts and
  failed keys in the action note and can re-read the slice's read tool for fresh state. A
  request to delete all goods from «Мои товары» is one `inventory.remove(all=true)` action and
  one card with the frozen count, not batches of 50 or repeated approvals.
- The policy and system-map text grow the first model round; the deterministic evaluation
  records the new baseline and keeps the first round under the 12 000-token objective.

## Amendment, 2026-12-24: several answers to one question

- `core.ask_user` takes `allow_multiple` (false by default); the model sets it when more than one
  option can be right at once, such as which sections, goods or suppliers to include. The card
  then shows checkboxes, and the person's own words join the chosen options instead of
  replacing them.
- `POST /v1/agent/clarifications/{id}/answer` takes `choices` beside `answer`. The server checks
  them against the question: only its options, one of them unless it allows several, own words
  only when it allows free text. A client that sends `answer` alone keeps working.
- The answer stays one text, each chosen option on its own line, so the model, the history and an
  older cabinet read it without a new shape. Migration `b7e3d1f9a4c6` adds the column with a
  constant default; the running release ignores it.
- Joining the options in the cabinet was rejected: a question without free text would refuse the
  joined text, and the server could not tell options from the person's words.
