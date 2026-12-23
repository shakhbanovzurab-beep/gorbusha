# ADR 0106 — Leo's execution architecture for complex multi-step tasks

- **Status:** accepted by the owner on 2026-12-19. Decisions 1, 3 and 4 were withdrawn on 2026-12-23 by
  [ADR 0120](0120-leo-changes-many-goods-by-one-rule.md): the plan and the subagent were never used. The
  stall thresholds of decision 2 are those of [ADR 0117](0117-leo-engine-knows-when-it-is-done.md).
- **Context documents:** [Leo architecture](../design/leo/ARCHITECTURE.md),
  [ADR 0103](0103-leo-context-compaction-and-recovery.md),
  [ADR 0104](0104-leo-no-artificial-work-limits.md),
  [inventory README](../../backend/src/gorbusha/features/inventory/README.md),
  [agent README](../../backend/src/gorbusha/features/agent/README.md).

## Context

A real store task — read all 1 306 goods, build a three-level category tree and file every
good — exposed three failures of the long-turn design:

- state and plans lived only in the model's context, so compaction and segment hand-offs lost
  task structure and the model could re-read the same pages indefinitely;
- a global 32 000-token input cap forced a long read of heavy product rows into dozens of
  `inventory.products` pages, `core.read_result` repetitions and 0 writes in 173 rounds;
- a deterministic bulk job had no batch/server-side executor: the model had to translate
  1 306 goods into individual calls instead of declaring compact classification rules.

The provider models already support wider context windows, and complex work needs isolated
subagents for bounded analysis without polluting the parent conversation. The existing
contracts, Action Gateway, checkpoints and tool routing had to stay compatible.

## Decision

1. **Durable Task Manager outside the model context.** `core.plan` stores a validated
   `TaskPlan` (goal + 1–30 stages with `pending|active|done|blocked` and a short result) in
   `RunWork.progress.plan`; the checkpoint persists it, every round receives a server-owned
   compact rendering of the current plan, and it survives context compaction, segment
   hand-offs and restarts. Updating the plan with a changed plan is real progress.
2. **Progress monitor and loop detection, not a work ceiling.** `ProgressState` counts new
   read call fingerprints, successful writes and changed plans as progress and resets the
   stall counter. Repeated reads, failed calls and no-op rounds raise `stalled_rounds`: at 6
   the model receives a server strategy-change note, at 12 tools are withheld for one honest
   final answer. A new state change resets the counter; ordinary multi-step work keeps no
   artificial call, page or round ceiling (ADR 0104). Progress is logged per round and a
   warning is logged when stalled.
3. **Coordination toolset for plan and subagent.** `core.plan` and `core.delegate` are grouped
   as the deferred `coordination` toolset, so the always-offered `core` schemas keep room for
   the common reads (`memory`, `tasks`, `notes`, `files`, `account`) in the 4 500-token tools
   segment. `core.load_toolset`'s description tells the model to use `coordination` for the
   durable task plan and isolated subagent; loading it adds both tools from the next round.
4. **Isolated subagents.** `core.delegate` runs one bounded, metered standard-route model call
   with a fresh system prompt and only the task, relevant data and requested JSON keys. It
   never sees the parent conversation, treats supplied data as data, returns a parsed JSON
   object and maps provider failures to typed tool errors. It is not an action tool.
5. **Per-model context windows.** `AI_MODEL_CONTEXT_TOKENS` maps `provider/model` names to
   input token ceilings (default `{}` keeps `AI_MAX_CONTEXT_TOKENS`). The agent context fitter
   uses the route primary model's configured window (else the smallest known route window,
   else the default cap), and `InputCaps` admits a request according to the route's configured
   models. Provider overflow recovery still compacts progressively; the mapping is copied by
   the staging env renderer.
6. **Compact reads and a server-side taxonomy executor.** `inventory.products` keeps its
   paged `full` view and adds `view="compact"`, returning all filtered goods as one
   `SKU<TAB>name` list within the 24 000-token result budget. `inventory.build_taxonomy` is a
   reversible Action Gateway write that accepts ordered `path` + `keywords` rules and
   exact-SKU overrides. A path lists 1–10 category names from any top-level category to the
   leaf, so the tree may have several roots (for example brands as top-level categories, with
   product lines or models below them); category names stay unique across the whole store and
   each name has one parent, and a name cannot repeat inside a path. Invalid paths or
   existing-parent conflicts return one English `problem` listing the unique path problems to
   fix at once. Its plan freezes every matched good and unmatched explicitly; its single
   transactional execution creates/reuses the unique category tree, assigns all matched goods,
   verifies the applied count, and returns cumulative assigned/total, misses and a `verified`
   flag. Goods already filed in any leaf category stay filed, so unmatched goods are refined
   by later calls with rules or overrides; the action is idempotent by effect key.
7. **Compaction references survive tight budgets.** The progress note refuses to render an
   empty omitted-only summary while entries remain; fitting folds more old rounds or shrinks
   so at least the newest progress entries with `result_ref`s remain readable.
8. **Deterministic provider routing and write-aware progress.** `AI_MODEL_PROVIDERS` maps a
   `provider/model` name to ordered OpenRouter endpoint slugs; chat requests for that model
   send `provider.order` with `allow_fallbacks: false`, so OpenRouter cannot silently switch
   an upstream between rounds while keeping the same model name. Unmapped models keep
   OpenRouter's default routing; a pinned endpoint fails visibly instead of moving to another
   provider. The run manifest records the provider order beside the generation terms. The
   policy and per-turn language line require every word written to the person, including any
   text before or between tool calls, to be in the answer language and call tools without
   narration; text a round writes before calling tools is dropped from the kept answer and
   the stream replaces the shown answer with `text.replace`, so a model's progress preamble
   never reaches the person. Step labels for category writes name the action (create, rename,
   reparent, move, markup, stock, delete) with count-aware wording. `ToolSpec.changed_field`
   makes a write count as progress only when its result reports changed data: no-op edits,
   repeated writes, failed retries and work after verified completion leave `stalled_rounds`
   rising. `ToolSpec.complete_field`
   (`inventory.build_taxonomy`'s `verified=true`) marks the task complete in durable progress
   and injects a server note telling Leo to answer instead of continuing edits; later tool
   rounds still accumulate stalls and end with tools withheld at 12. `inventory.edit` names
   the missing `product_id`/`id` and change index in its `not_found` error.

## Consequences

- Complex tasks can keep their plan and progress with a small number of model rounds; the
  1 306-goods scenario is two tool rounds plus the final answer in the deterministic
  integration test, and the taxonomy action runs in one database transaction with replay
  safety.
- The taxonomy action can express trees of 1–10 levels with multiple top-level categories
  and explicit exceptions; it is bounded by 200 rules and 500 overrides per call, returns
  unmatched goods explicitly, and requires category names to have one parent in a store
  (the existing category model stores products by category name).
- Existing tools and APIs remain backward compatible: `view` defaults to `full`, `compact`
  is additive, the new tool is additive, existing context limits and tool toolset size limits
  keep their defaults (except the maximum tools per toolset raised from 8 to 9 for
  `inventory.build_taxonomy`), and the deferred `coordination` toolset needs no existing route
  change.
- Staging must set `AI_MODEL_CONTEXT_TOKENS` for the deployed Leo model (for example
  `{"deepseek/deepseek-v4.1-flash-1214":128000}`) to verify the wider-window path; with `{}`
  the old 32 000-token cap still applies. It must also set `AI_MODEL_PROVIDERS` (for example
  `{"deepseek/deepseek-v4.1-flash-1214":["morph/fp8"]}`) so OpenRouter keeps one fast upstream
  per model across rounds; without it OpenRouter's default routing can return different
  upstream implementations of the same model.
- Tests cover: plan persistence across segment hand-offs, stall warnings and forced stop,
  progress accounting (including no-op writes and post-completion manual edits), isolated
  subagent request/response, dynamic route limits and input caps, compact goods view,
  1306-goods 3-level taxonomy under 180 s with DB verification and idempotent replay,
  brand-root 2- and 3-level trees reusing existing categories without a wrapper root,
  reparent-then-delete flattening that keeps goods filed, partial unmatched reporting and
  overrides, provider-pinned request bodies, informative missing-target edit errors, and
  routing budget retention.
