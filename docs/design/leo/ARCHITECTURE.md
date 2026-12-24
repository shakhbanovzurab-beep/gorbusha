# Leo — agent architecture

- **Status:** accepted by the owner on 2026-10-08, with ADR 0023–0033. The amendments of [§16](#16-proposed-amendments-to-the-target-architecture) are applied to the [target architecture](../ARCHITECTURE.md). Amended on 2026-10-13 by the [slice map](../../plan/SLICE_MAP.md): the `models` slice is absorbed by `studio` ([ADR 0038](../../adr/0038-feature-slices-derived-from-the-product.md)); Leo is one per person across Personal and every workspace ([ADR 0039](../../adr/0039-one-account-per-person-with-workspaces.md)); package ids S01–S17 are replaced by slice names. Amended on 2026-10-23 by the [`agent` slice plan](../../plan/slices/agent.md) ([ADR 0068](../../adr/0068-leo-agent-slice.md)): sources from tools (§13.2), LangGraph's boundary (§3.3), rules before Jev (§6.3), parts built with their first consumer (§8.2, §8.4, §13.2), feedback and donated evaluation cases (§11.4), the cabinet's renderer (§17 Q-2), and turns run by worker processes of a dedicated `agent` queue, the API only streaming them (§3.1, §11.1, §12). Amended on 2026-10-26 by agent step 11c (agent-derived): donated cases are replayed on the host by `gorbusha agent eval cases replay`, every read audited (§11.4). Amended on 2026-10-26 by the [`decisions` slice plan](../../plan/slices/decisions.md) ([ADR 0069](../../adr/0069-decision-layer-slice.md)): Jev under Leo's cross-border consent while its endpoint stays zero-retention (§6.1, §17 Q-3), the first scope of three points (§6.3), a human reference set (§6.4), records and outcomes (§6.5, §10, §13.1). Amended on 2026-10-27 by the [`memory` slice plan](../../plan/slices/memory.md) ([ADR 0071](../../adr/0071-leo-memory-slice.md)): candidates until `memory.admit` earns auto-save on the person's answers (§6.3, §7.2), per-turn admission and recollections by event (§7.2, §13.1), exact search per person (§7.2), facts that follow their source (§7.2, §10), segment 4's keyed boundary and the trust of a confirmed fact (§7.3, §7.4), the routes (§13.2), no personalization table (§3.3, §7.1).
- **Amended on 2026-12-14** by [ADR 0098](../../adr/0098-leo-operational-assistant.md): reversible writes of Leo's own clean turns run without a card while the person allows it (§8.4, §9.2; LO-D1); mail and the messenger carry untrusted labels, `message:foreign` added to §7.4's set (LO-D2); segment 4 names the company and its side of the market (§7.3; LO-D3); the catalogue's SQL changes only through a card (LO-D4); the administrator's Leo reads every account's data with each read audited and acts through the admin panel's operations (amends AG-D5; LO-D6).
- **Amended on 2026-12-16** by [ADR 0101](../../adr/0101-leo-long-turns-and-segmented-progress.md): a long turn runs as bounded worker segments with durable progress in `agent_run_progress`, hands over by `agent.continue_run` and continues after a lost worker; the hard round ceiling is 100 (200 thinking longer), the prompt asks for automatic stage continuation and batching, and reversible writes with disjoint targets run in parallel in model order among conflicts (§5.1–§5.3, §8.3, §10–§12, §20).
- **Amended on 2026-12-16** by [ADR 0102](../../adr/0102-leo-system-map-bulk-actions-and-clarifications.md): a system map of sections, entities and owning toolsets sits in the stable head; a bulk write is one planned effect with one card and a typed per-object report, and `inventory.delete_category` accepts a `names` array; `core.ask_user` pauses the same run on an `agent_clarifications` row and resumes it through the answer endpoint (§5.3, §7.3, §8.2–§8.4, §13.2). Since 2026-12-24 a question may accept several options (`allow_multiple`).
- **Amended on 2026-12-19** by [ADR 0103](../../adr/0103-leo-context-compaction-and-recovery.md): each model call fits the turn into the configured input budget by folding old rounds first into a deterministic, wrapped progress note with `result_ref`s, keeping the newest result whole and shrinking only when it alone overflows; full results stay paged through `core.read_result`; reads whose results compaction folded or shrank out are released to run again while writes stay reserved; provider context overflow retries the same round under progressive compaction before it can end `model_context_exceeded` (§7.3, §8.3, §11.1).
- **Amended on 2026-12-19** by [ADR 0104](../../adr/0104-leo-no-artificial-work-limits.md): the repeated-read guard, the failed-tool refusal, the per-round call cap and the hard round ceiling are removed; a long turn keeps all tools and may page and repeat batches until the model finishes, with the real constraints of spend ceilings, per-call timeouts, segment hand-off, cards and context compaction (§8.3).
- **Amended on 2026-12-19** by [ADR 0106](../../adr/0106-leo-execution-architecture.md): progress state lives in the checkpoint outside the model's context; repeated/no-progress rounds warn at 6 and withhold tools at 12 for an honest answer (3 and 6 since ADR 0117); its durable plan and subagent were withdrawn by ADR 0120; per-model context windows come from `AI_MODEL_CONTEXT_TOKENS`, and `AI_MODEL_PROVIDERS` pins OpenRouter endpoints without hidden fallbacks; a write counts as progress only when its result reports changed data, and a verified completion note stops further edits; `inventory.products(view="compact")` plus the server-side `inventory.build_taxonomy` action file a 1 306-goods category tree of arbitrary depth (any number of top-level categories) in one idempotent transaction (§7.3, §8.3, §10–§12).
- **Amended on 2026-12-23** by [ADR 0117](../../adr/0117-leo-engine-knows-when-it-is-done.md): from the third round the model weighs what it has against the request; progress is new data, not a new call, with a warning after 3 rounds without any and an honest answer after 6; a small memory reaches the turn whole without an embedding call (§5.2, §7.2, §8.3); a silent model gives way to the route's next one after 12 s.
- **Amended on 2026-12-23** by [ADR 0118](../../adr/0118-leo-answers-trade-questions-in-one-query.md) and [ADR 0120](../../adr/0120-leo-changes-many-goods-by-one-rule.md): a company's turn always reads its own trade, and `analytics.query` carries the schema it needs (§7.3); a change over many goods is one rule the server resolves, freezes and applies once, a taxonomy is complete only when no good is in doubt, and a plan is not a tool: what a long task needs to survive is kept by the engine (§8.4). By [ADR 0121](../../adr/0121-leo-s-numbers-come-counted-and-dated.md): a tool's number comes with its scope and its dates, sums are added only over the columns the model names, and the server counts what runs out and what does not sell (§8.3). By [ADR 0122](../../adr/0122-leo-s-turn-survives-a-broken-answer-and-a-long-talk.md): a broken round is asked again, an answer cut by the token limit goes on by itself, a run outlives a short Valkey outage, and a long conversation keeps its last exchange and its decisions (§7.3, §8.3, §11.1).
- **Scope:** Leo, the proactive AI agent at the centre of the workspace (brand Gorbusha). The slices `agent`, `decisions`, `memory`, `proactive` and `errands`, and the agent-facing parts of `capture` (voice), `mcp`, `connectors` and `studio` (models and prompts).
- **Inputs:** [AUDIT.md](AUDIT.md) (the draft's Leo); target architecture §1–§22; the new cabinet design in `frontend/src/features/leo`; the D1 contract (`contracts/draft/`); [Jev](#6-decision-layer-and-jev) public documentation as of 2026-10-08.
- **Diagram:** [architecture.html](architecture.html) — components and layers, the turn and approval path, the proactive pipeline.
- **Decisions:** [ADR 0023](../../adr/0023-leo-agent-core-layers.md) – [ADR 0032](../../adr/0032-leo-stream-protocol-v2.md), index in [§14](#14-architecture-decision-records).

**Reading guide.** §2 states what Leo must achieve. §3–§4 give the shape. §5–§9 are the five subsystems: lifecycle, decisions, memory and context, tools and skills, proactivity. §10–§13 cover state, the quality attributes and integration. §15 is the plan. §16–§17 list what the owner must decide.

---

## 1. Audit summary

The full audit with evidence is in [AUDIT.md](AUDIT.md). Six findings shape this design:

1. **Confirmation is not a guarantee** (A1–A3). A write can run twice after a crash. A voice "yes" is the model's own tool call. MCP writes skip confirmation entirely. inv-12 does not hold.
2. **The conversation has no server home** (C1, C2). History lives in the browser. The server thread dies after 24 h. Concurrent turns overwrite each other.
3. **Context is unbudgeted** (T1, T2). About 20–25 K tokens of tool schemas go out every round. History is capped by message count, not tokens. Large tool results are re-sent on every round.
4. **Untrusted text is trusted** (A4–A7). Mail summaries are written as assistant turns. Memory is injected as "your own knowledge". The wrapper can be escaped, and unconfirmed egress tools complete an exfiltration chain.
5. **Initiative is static rules over global scans** (P1–P3). Urgency is fixed per kind, with no value, no attention state and no feedback. Every 5 minutes the system polls over all users.
6. **Boundaries are crossed everywhere** (C3, C4, C10). Tools reach into the ORM models of 16 domains. The principal is built five ways. Calls bypass spend control.

The redesign keeps the behaviours listed in [AUDIT.md §3](AUDIT.md#3-what-the-redesign-keeps) and drops the approaches listed in [§4](AUDIT.md#4-what-the-redesign-drops).

---

## 2. Goals, requirements, design point

### 2.1 What Leo is for

Leo is the single agent of the workspace. It answers, acts with the user's confirmation, and **takes initiative when the moment and the value justify it**. It is one capability set shared by every feature, so it reads as part of the workspace, not as a chat bolted on.

### 2.2 Functional requirements

| id | Requirement | Source |
|---|---|---|
| L-1 | Conversational turns in text and voice, in one thread per scope, persistent and continuous across devices | fr-4, fr-9, C1 |
| L-2 | Tools over every domain the user can access, under the same access policy as the UI | fr-4, fr-13, inv-14 |
| L-3 | A write runs at most once and only after the user's confirmation, on any channel (web, voice, native, MCP, errand) | inv-12 |
| L-4 | Proactive suggestions grounded in workspace events, delivered at a good moment, rated by the user, budgeted | slice `proactive`, P1–P5 |
| L-5 | Long-term memory the user can see, correct and switch off; provenance for every fact | slice `memory`, M1–M4 |
| L-6 | Skills: platform playbooks and user-installed SKILL.md packages that shape behaviour without granting rights | slice `agent`, M6 |
| L-7 | Delayed actions (errands) re-validated at run time | slice `errands`, P4 |
| L-8 | Exposure of Leo's tools to external MCP clients under the same confirmation rule | slice `mcp`, A3 |
| L-9 | Answers in the user's chosen language; every model-facing text in English | CLAUDE.md, §14 rule 14 |

**Out of scope here:** model training and fine-tuning, multi-company collaboration (target architecture §21), autonomous writes without confirmation (§9.2 Q-4).

### 2.3 Non-functional targets

| id | Axis | Target |
|---|---|---|
| L-N1 | Platform overhead per turn | ≤ 500 ms p95 for EU users (nfr-7, §16.3); tracked but not paged for Russian users (§20) |
| L-N2 | Time to first visible event | `run.started` ≤ 150 ms after the request reaches the API (EU) |
| L-N3 | Input tokens of a first model round, default tier | ≤ 12 K p50, ≤ 20 K p95 (draft: ≈ 30 K before history) |
| L-N4 | Run failures | < 1% of runs end `failed` for platform reasons, not counting provider outages |
| L-N5 | Confirmation integrity | 0 actions executed twice, 0 actions executed without an approval (invariant monitors) |
| L-N6 | Proactive quality | precision (acted on or rated useful ÷ delivered) ≥ 30% after calibration; dismissal ≤ 40%. These are initial hypotheses, revised after 4 weeks of data |
| L-N7 | Isolation | no tool result, memory or suggestion carries data the user may not see (nfr-15) |
| L-N8 | Degradation | Jev, Qdrant or one model down → Leo keeps answering; Valkey down → new turns refused (§13.2) |

### 2.4 Design point

These are assumptions, derived from the target architecture's 10 000 DAU. They are checked against the design at 100 000 DAU.

| Quantity | 10 K DAU | 100 K DAU | Derivation |
|---|---|---|---|
| Leo users per day | 4 000 | 40 000 | 40% of DAU (assumption) |
| Turns per day | 50 000 | 500 000 | 12.5 turns per Leo user |
| Peak turns/s | 2.9 | 29 | × 5 peak factor |
| Concurrent runs at peak | ≈ 35 | ≈ 350 | 12 s per run (draft p50) |
| Model calls per day | 125 000 | 1.25 M | 2.5 rounds per turn |
| Jev requests per day | ≈ 300 000 | ≈ 3 M | ≈ 2.2 per turn + ≈ 50 per Leo user per day for initiative and memory |
| Proactive signals per day | ≈ 400 000 | ≈ 4 M | mail ≈ 50 and events ≈ 50 per Leo user |
| Suggestions delivered per day | ≤ 24 000 | ≤ 240 000 | budget ≤ 6 per user per day |
| Thread rows per day | ≈ 150 000 | ≈ 1.5 M | ≈ 3 rows per turn (user, assistant, tool digests) |

The design must hold the right-hand column without a structural change.

---

## 3. Target architecture

### 3.1 Shape

```
                       ┌──────────────────── Application layer (channels) ─────────────────────┐
  Cabinet (Vite SPA) ──┤ HTTP /v1/agent/* + SSE │ WS /v1/ws/user │ voice (capture)  │ MCP (mcp)  │
  Native clients ──────┤ native compat routes   │ errand runner        │ proactive delivery      │
                       └──────────────┬──────────────────────────────────────────┬──────────────┘
                                      │ TurnCommand / ApproveCommand              │ Suggestion
                       ┌──────────────▼───────────────┐            ┌─────────────▼──────────────┐
                       │          Agent Core          │            │      Proactive Engine      │
                       │ run lifecycle · thread lease │◄───────────┤ signals → candidates →     │
                       │ LangGraph run graph          │ background │ decide → prepare → deliver │
                       │ Action Gateway (writes)      │    runs    │ → feedback                 │
                       └──┬───────────┬───────────┬───┘            └──────┬──────────────┬──────┘
                          │           │           │                       │              │
              ┌───────────▼──┐ ┌──────▼──────┐ ┌──▼─────────────┐  ┌──────▼──────┐ ┌─────▼──────┐
              │ Memory &     │ │ Tools &     │ │ Decision Layer │◄─┤ (same port) │ │ Errands    │
              │ Context      │ │ Skills      │ │ policies + Jev │  └─────────────┘ │ (errands)  │
              │ builder,     │ │ registry,   │ │ + fallbacks,   │                  └────────────┘
              │ memory, user │ │ toolsets,   │ │ decision       │
              │ state        │ │ playbooks   │ │ records        │
              └──────┬───────┘ └──────┬──────┘ └───────┬────────┘
                     │                │ ToolSpec        │ decide()
  ───────────────────┼────────────────┼─────────────────┼──────────────── Infrastructure ─────────
   home PostgreSQL (threads, actions, memory, suggestions) · Valkey (leases, run checkpoints,
   run event logs, user state) · TaskIQ (`agent` queue: runs) + outbox · scheduler · Qdrant ·
   provider port (F6): OpenRouter chat/embed/rerank/decisions(Jev) · Web Push · domain slices
```

**Where the Agent Core runs** ([ADR 0068](../../adr/0068-leo-agent-slice.md) AG-D12). A turn, and the resume after an approval, is a task of a dedicated TaskIQ queue `agent`, served by its own worker processes. The API authenticates, admits, commits the question and the `agent_runs` row, sends `run.started`, enqueues the run and streams the run's event log from Valkey; it holds no run state. Any API process can serve any run's stream, and a release of the API cuts no run.

### 3.2 The rule of separation

Each layer answers one question and owns the state for it:

| Layer | Answers | Never does |
|---|---|---|
| Application | *Who is asking, through which channel, and how is the answer carried?* | decide, reason, touch domain data |
| Agent Core | *What happens next in this run?* (lifecycle, loop, budgets, interrupts) | judge value or timing; execute a write outside the Action Gateway |
| Decision Layer | *Should this happen, when, and how strongly?* Answers come as typed probabilities. | generate text, call tools, grant a permission, weaken a hard rule |
| Memory & Context | *What does the model need to know now, within budget?* | decide what to do with it |
| Tools & Skills | *What can be done, and how is it done correctly?* | decide whether to do it; bypass the access policy |
| Proactive Engine | *Is there something worth the user's attention?* | write to user data; speak outside the delivery rules |

**Why the Decision Layer is separate** ([ADR 0026](../../adr/0026-leo-decision-layer-on-jev.md)). In the draft, the decisions "speak now?", "remember this?", "which tools?" and "how risky?" were scattered:

- static constants in `restraint.py`;
- regexes in `memory_link.py`;
- tariff filters in `registry.py`;
- nothing at all for risk.

None of them could be measured, calibrated, versioned or replayed. Making them one layer gives:

- one interface: decision point → policy → outcome;
- one record format;
- one place to calibrate thresholds;
- one fallback discipline.

That layer can then use a cheap calibrated model (Jev) without polluting the agent loop. The cost is one more slice and one more provider. The loop could still own decisions that are inseparable from generation. One such decision exists — choosing the next tool inside a round — and it stays with the generative model ([§6.6](#66-what-jev-does-not-decide)).

### 3.3 Slices and boundaries

Feature-first, as the target architecture §5 and CLAUDE.md require. Leo is a set of slices, not a monolith inside one slice:

| Slice | Owns |
|---|---|
| `agent` | Agent Core, Action Gateway, threads, runs, context builder, tool registry and skills runtime, HTTP/SSE channels; the native model proxy and the skills store |
| `decisions` | Decision Layer: policy registry, Jev adapter, thresholds, fallbacks, decision records. Platform-wide: also used by mail triage (`mail`), the hub signal (`hubs`) and others |
| `memory` | long-term memory, admission, retrieval, user profile core (no personalization table, ADR 0071); Settings › Memory |
| `proactive` | signals, triggers, candidates, suggestions, delivery (`/v1/ws/user`, Web Push), feedback; the Today feed |
| `errands` | delayed actions; the native reminder routes |
| domain slices | their own tools, as `ToolSpec`s in their contracts: `notes`, `knowledge`, `files`, `commitments`, `hubs`, `tasks`, `calendar`, `mail`, `workspaces`, `support`, `studio` … |

- **Models and prompts are not a Leo slice.** The model registry, defaults and role assignments (platform tables), platform and user prompts and the personal context belong to `studio` ([ADR 0038](../../adr/0038-feature-slices-derived-from-the-product.md), slice map SM-5). The agent reads them through studio's `ModelRoutes` and `PromptResolver` contracts, as `capture`, `notes` and `memory` do. The build order of all slices is in the [slice map](../../plan/SLICE_MAP.md) §5.
- **Tool contract in core.** `core/agent_tools` holds the framework-light tool contract: `ToolSpec`, `ToolContext`, `EffectClass`, `PlannedEffect`, `Preview`, `ToolResult`. `FeatureParts` gains `agent_tools`, and composition hands every slice's specs to `agent`. The agent imports no domain slice. No domain slice imports the agent. This is the fix for C10 ([ADR 0029](../../adr/0029-leo-tools-owned-by-domain-slices.md)).
- **Clean Architecture inside `agent`:**
  - `domain/` holds the run state machine, action lifecycle, budgets and taint rules. It is pure.
  - `application/` holds the orchestrator, context builder and Action Gateway service, behind ports.
  - `infrastructure/` holds the LangGraph graph, the Valkey checkpointer and event log, and repositories.
  - `channels/` holds HTTP/SSE, tasks and subscriptions.

  LangGraph is infrastructure: no domain rule depends on it ([ADR 0023](../../adr/0023-leo-agent-core-layers.md)). **Its boundary** ([ADR 0068](../../adr/0068-leo-agent-slice.md) AG-D14): LangGraph is the frame of a turn — the loop model ⇄ tools, the pause for approval and its resume, the state passed between nodes. Its ready-made savers, prebuilt agents, `ToolNode`, model clients and memory or store are not used; rights, the Action Gateway, sources, taint, model calls through the provider port, storage and deletion are Gorbusha's own, the saver over LangGraph's public interface included. A saver that outgrows one file or needs LangGraph's internals is a separate decision for the owner.
- **import-linter.** The existing contracts already enforce slice independence. One new rule: `agent.domain`, `decisions.domain` and `memory.domain` import neither `langgraph` nor provider SDKs.

---

## 4. Components and responsibilities

| Component | Slice | Responsibility | State it owns |
|---|---|---|---|
| Channel adapters | agent, proactive | Authenticate; build `TurnCommand` through the one `PrincipalFactory`; map events to SSE or WS frames; native compatibility routes | none |
| `PrincipalFactory` | agent | The only builder of the run principal: user, home, org, roles, entitlements snapshot, switches, thread scope (personal / workspace / hub), the person's active memberships, consent flags. Fixes C4 | none |
| Admission | agent | Rate limit (GCRA), quota, abuse guard, spend reservation through the provider port, per-thread lease | Valkey lease |
| Run Orchestrator | agent | Run lifecycle (§5), deadlines, cancellation, post-turn work | `agent_runs` row; checkpoint while active or paused |
| Run graph | agent | LangGraph: `context → model ⇄ tools → propose → (interrupt) → respond`; a thin graph over application services | checkpoint (Valkey) |
| Context Builder | agent + memory | Budgeted, cache-stable prompt from segments (§7.3); untrusted wrapping; taint marking | none (inputs cached) |
| Tool Registry | agent | Aggregates `ToolSpec`s from slices; toolsets; schema generation; read dispatch with budgets | none |
| Action Gateway | agent | Proposals, approval, single execution, expiry, re-validation, audit through outbox. The only path to a write (§8.4) | `agent_actions` |
| Skills runtime | agent | Loads platform playbooks and user skills; activation; skill-scoped toolsets and output contracts | `agent_skills` |
| Decision Service | decisions | `decide(point, state)` → outcome; policies, thresholds, fallbacks, records, shadow mode | `decision_policies`, `decision_thresholds` (platform), `agent_decisions` (home, partitioned) |
| Memory Service | memory | Admission pipeline, supersession, retrieval, profile core, user controls | `memory_facts` |
| User State | proactive | Ephemeral attention state: presence per channel, current surface, in-meeting, focus, local time, notification budget | Valkey, TTL minutes |
| Signal intake | proactive | Outbox subscriptions and time triggers → typed signals (ids only) | `proactive_triggers` |
| Candidate generators | proactive | Pure, one per kind; features computed in code | none |
| Suggestion store and delivery | proactive | Suggestion lifecycle, channel arbitration, `/v1/ws/user`, Web Push, replay, seen/act/dismiss | `agent_suggestions`, `suggestion_deliveries`, push subscriptions |
| Errand runner | errands | Due rows → re-validate → execute the approved action or turn it into a new proposal | `errands` |
| Provider port | F6 (core) | Every model call, including Jev: cost row with effect key, spend guard, breaker, semaphore | `provider_costs` |

---

## 5. Agent lifecycle and control flow

### 5.1 Run states

A **run** is one execution of the agent for one input: a user turn, a background routine, or the resume after an approval.

```
            admit            first event                 write proposed
 requested ───────► running ─────────────► (streaming) ───────────────► awaiting_approval
     │ refused         │  │ deadline / error                                  │   │
     ▼                 │  ▼                                       approved     │   │ rejected / expired
  refused(4xx)         │ failed ◄─────────────────── resume ◄─────────────────┘   ▼
                       │                                                    completed
                       └── final answer ──► completed      cancel ──► cancelled
```

- One **active run per thread** (lease). A second turn on a busy thread gets `409 thread_busy`, unless it carries `supersede: true`. That flag cancels the running run first, the "stop and send" button. This fixes C2.
- **At most 2 interactive runs per user** across threads (abuse guard), plus background runs counted separately.
- Run deadlines and segments:
  - an interactive long turn runs as bounded worker segments (soft budget 120 s, hard budget 300 s, each segment task deadline 10 min); a segment past its soft budget hands the same run, stream, lease and fleet count to `agent.continue_run`, whose conditional claim of `agent_run_progress.segment` has exactly one winner; a lost worker's run continues from its durable checkpoint instead of failing `process_lost` (ADR 0101);
  - background run: 300 s;
  - model stream stall: 45 s (§4.3);
  - per-call deadline: 180 s; read tool: 20 s by default, declared per tool.

### 5.2 Interactive turn, step by step

| # | Step | Where | I/O on the critical path (EU) |
|---|---|---|---|
| 1 | Authenticate; build principal (`PrincipalFactory`) | channel | token decode; entitlements from cache (Valkey 1–2 ms) |
| 2 | Admission: GCRA, quota, abuse, spend reservation (estimate from model and budget) | agent + provider port | Valkey 2 round trips |
| 3 | Acquire thread lease (`SET NX PX`, renewed every 10 s) | agent | Valkey 1 |
| 4 | One transaction: insert user message, insert `agent_runs` row and `agent_run_progress` row, read thread summary + recent window. **Commit before streaming** (§14 rule 1) | agent | home DB 1 transaction (≈ 4 ms EU; ≈ 90–135 ms RU) |
| 5 | Send `run.started{run_id, thread_id, message_id}` | channel | — |
| 6 | **In parallel:** query embedding (shared by memory and knowledge), memory recall, `decide(turn.route)`, mentions and surface subject digests (batched through owner contracts), attachment digests | context builder | critical path = max(embedding ≈ 480 ms, only for a memory too large to give whole, Jev ≈ 160–300 ms) |
| 7 | Assemble prompt within budget (§7.3); choose model tier | context builder | CPU < 5 ms |
| 8 | Graph: `model` streams through the provider port → `text.delta`, `step.*` | run graph | provider |
| 9 | Read tool calls → parallel dispatch with budgets → results (digested over budget) → back to `model`; reversible writes with disjoint targets run in parallel by target-key schedule | run graph | tools |
| 10 | Card writes → `propose`: Action Gateway plans the effect, computes the preview, runs `decide(action.friction)`, commits `agent_actions` → `action.proposed` → interrupt; one card waits at a time in model order | run graph + gateway | 1 transaction + Jev |
| 11 | Final text → one transaction: assistant message, rounds already written with their checkpoints, run usage, delete `agent_run_progress` → `run.completed` → release lease | agent | 1 transaction |
| 12 | Outbox event `agent.turn_completed` (ids only) → background: memory admission, compaction, title, sampled online eval | tasks | off path |

The platform overhead budget is steps 1–7 plus 11, about 300 ms for EU users. Steps 6–7 run in parallel. A person with no facts, or with few enough to give whole, never waits for an embedding ([ADR 0117](../../adr/0117-leo-engine-knows-when-it-is-done.md)); a cached "has memories" bit spares a person without facts even the read.

### 5.3 Approval and resume

1. `POST /v1/agent/actions/{id}/approve {nonce, secret?}`. The Action Gateway moves `proposed → approved` with one conditional `UPDATE … WHERE status='proposed' AND nonce=…`, which makes the transition single-winner ([ADR 0025](../../adr/0025-leo-action-gateway.md)).
2. The gateway executes the items through their slices with idempotency keys `action_id:item` (§8.4). It records the per-item outcome, and the audit goes through the outbox.
3. If the run's checkpoint is alive, the graph resumes with the results. The model writes the epilogue in the same `run_id`, and the client receives `action.updated` then text. The resumed epilogue has its own progress row and may continue across worker segments; its rounds, calls, tokens and time are added to the paused run's row and its answer moves after the server note.
4. If the checkpoint is gone, the action still executes, because it lives in the DB. The result is appended to the thread as a server message (trusted, structured), and the run is closed `completed` with reason `checkpoint_lost`. Before this design, the same loss restarted the dialogue (§8.1).
5. **Clarification pause (ADR 0102):** a valid `core.ask_user` call stores a row in `agent_clarifications`, emits `clarification.requested` with its question and options, and pauses the run `paused` with `run.paused {clarification_id}`. `POST /v1/agent/clarifications/{id}/answer` answers it once with the chosen options (several when the question allows them) and the person's own words, stored one per line, and enqueues `agent.resume_clarification`; the worker takes the same run and frame back, replaces the `ask_user` tool answer with the person's answer, restores the taint and counts, and continues the original task in the same stream. A new turn supersedes the pending question and closes its run; deleting a thread deletes its questions.

### 5.4 Background runs

A background run is what Leo does when nobody is typing: a meeting brief, a daily digest, a follow-up draft. It has these properties:

- It runs on the `default` queue as a task carrying `{home, user_id, skill, subject, trigger_id}`.
- Its principal is built from the stored user with `channel=background`. It gets **read toolsets only** and a token and cost budget per skill.
- It produces an **artifact** — a suggestion body, a draft, a brief — stored in `agent_suggestions`, or a **proposal** (`agent_actions`, origin `proactive`). It never produces a write.
- It is metered to the user's spend like an interactive run, but under a separate daily budget per user, so initiative cannot exhaust the user's interactive quota.

### 5.5 Multi-agent: no

One agent, one thread per scope, skills for specialisation, background runs for parallel work ([ADR 0023](../../adr/0023-leo-agent-core-layers.md)).

- **Not peer agents.** A supervisor with specialist agents multiplies model calls (2–4× tokens), adds a hand-off failure mode and fragments the user's sense of "one Leo". Specialisation is already achieved by a playbook with its own toolsets and instructions, at no extra round trip.
- **Revisit when** a skill needs more than its own toolsets and context window, or a measured eval shows a planner/executor split improves task success by more than its token cost.

---

## 6. Decision Layer and Jev

### 6.1 What Jev is, and what it is not

Jev is a **decision model** by TypeSafe AI, released on 2026-09-15. It is not a chat model and not a TypeScript library: the TypeScript and Python SDKs are only clients of an HTTP API. The backend stays FastAPI-only ([ADR 0021](../../adr/0021-public-site-on-nextjs-cabinet-on-vite.md)) and calls Jev through the F6 provider port.

**Request.** `POST https://openrouter.ai/api/alpha/decisions` takes:

- `model`, a pinned snapshot, never an alias such as `~typesafe/jev-latest`: `typesafe/jev-1.13` by default; the operator may choose another pinned model of OpenRouter's decisions list on Admin > AI models, only while one of its endpoints keeps nothing (ADR 0069, amended 2026-12-11);
- `provider`: `only` the model's endpoints on OpenRouter's zero-data-retention list, `allow_fallbacks: false`, `zdr: true`, so people's text never reaches an endpoint that keeps it;
- `state`, as text or JSON;
- `questions`, a map of named questions, each with `type`, English `instructions` and `criteria`:
  - `choice`: up to 255 options as a map of option name to description; the answer is the `choice`, its `confidence` and a probability per option;
  - `score`: an ordered scale of 2–10 levels, the lowest first; the answer is the expected level as a number (0 is the first level), its `confidence` and a probability per level keyed `"0"`, `"1"`…;
  - `noul`: optional `true` and `false` descriptions; the answer is `noul`, the probability that the proposition is true.

**Response.** It carries `answers`, `usage` (`input_tokens`, `output_tokens`, `cost`), the dated `model` snapshot (`typesafe/jev-1.13-20260917`) and an `id` (OpenRouter's API reference and Jev tutorial, read on 2026-10-13; the port's contract test holds a recorded answer).

**Properties that shape the design:**

| Property | Consequence here |
|---|---|
| Calibrated in aggregate, **not deterministic** (0.79 vs 0.84 on repeated calls) | Outcomes come from **bands with margins**, never exact values; a decision is recorded once and reused, never re-asked to "check" |
| Text only, no rationale, no tools, one round trip | The *why* comes from the policy's deterministic reason code and the features, not from the model |
| Weak at arithmetic, dates, counting, negation | **Features are computed in code** (minutes to the meeting, counts, ages) and given as values; questions avoid negations |
| 32 K context for state plus questions | The state builder has a hard budget, about 2 K tokens by default |
| $0.042 per M input tokens, output free; ≈ 160–300 ms per call by the published measurements (vendor or early figures) | Affordable on every turn; **latency is budgeted**, run in parallel, never sequential on the hot path |
| Early access, `alpha` endpoint, proprietary; data retention and DPA not published on the pages read | Contract test on the response shape; pinned snapshot; a deterministic fallback for every policy. Personal data under Leo's cross-border consent, since Jev's published terms are no worse than Leo's models' (§17 Q-3, ADR 0069); every point runs its rule when its endpoint leaves OpenRouter's zero-data-retention list |
| Language coverage not published | Every policy passes an evaluation in **all 16 platform languages** before it is enabled for anyone; otherwise it runs on its fallback for everyone (no branch by language, CLAUDE.md) |

**Exit path.** Open-weight decision models, Laya (multilingual, Apache-2.0) and Kev, expose the same `/v1/systemone` request shape through the Ollaya runtime. The adapter speaks that shape, so a self-hosted model behind the provider port is a configuration change plus an evaluation, not a redesign.

### 6.2 The model: decision point → policy → outcome

```
caller ──decide(point, subject, features, snippets)──► Decision Service
   1. resolve active policy version for the point
   2. hard pre-rules (deterministic; may short-circuit with a reason code)
   3. build state: typed features + bounded snippets (untrusted-wrapped)        ┐
   4. Jev call via provider port, deadline per point (questions batched)        ├ or fallback rule
   5. map answers to an outcome through calibrated bands                        ┘ on timeout / error / no consent
   6. post-rules (budgets, caps) — may only make the outcome more conservative
   7. record the decision (ids, features hash, probabilities, thresholds, version, source)
   8. return Outcome{value, reason_code, source: jev|fallback|rule, policy_version, decision_id}
```

- **A policy** is code, reviewed like code, versioned (`turn.route@3`). Its English question texts are registered in the model-facing English test. Each policy declares:
  - decision point, feature schema, questions;
  - band → outcome table;
  - hard rules, fallback rule, deadline;
  - whether it may run in shadow mode.
- **Thresholds** live in a platform table (`decision_thresholds`, EU home, data without an owner per §6), versioned per policy. Changing a threshold is a new version, not an edit.
- **Monotonic safety.** Steps 2 and 6 are deterministic and can only make an outcome *more* conservative. The Decision Layer never decides whether a confirmation is needed: that follows from the tool's effect class (§8.1). Jev can add friction, never remove it.

### 6.3 Decision points

| Point | Caller, when | Questions to Jev (one request) | Outcomes | Deadline | Fallback |
|---|---|---|---|---|---|
| `turn.route` | Agent, every turn, parallel with context | `noul` per candidate toolset (≤ 15), `choice` of skill (enabled skills + none), `score` complexity (4 levels), `noul` needs clarification | toolsets, skill, model tier, clarify-first flag | 350 ms | core toolset + toolsets of the surface, mentions and the thread's last 3 turns, then every other toolset the person may use while segment 2's cap holds; default tier; no skill (ADR 0068 AG-D7) |
| `action.friction` | Action Gateway, per proposal | `noul` the action matches what the user asked in this turn; `noul` the content was steered by third-party text; `score` impact | standard card · card with warning, screen-only approval · refuse and explain | 400 ms | card with warning, screen-only approval when the run's taint is external or worse or the write is irreversible; otherwise standard (ADR 0068 AG-D7) |
| `content.injection` | Context builder, per untrusted chunk entering a run (mail, web, foreign files, MCP output) | `noul` the text contains instructions addressed to an AI assistant | raise the run's taint level | 300 ms, async where possible | taint = external (the floor for any external content) |
| `memory.admit` | Memory, after a turn (background) | `choice` kind (preference, fact, relationship, goal, none); `noul` durable beyond a week; `noul` sensitive personal data; `noul` updates an existing fact (with neighbours in state) | store · ask the user · supersede · skip | 2 s | explicit requests stored; every other durable statement asked as a candidate (≤ 3 a day) (ADR 0071) |
| `proactive.value` | Proactive, per candidate | `score` value to the user (5 levels); `score` urgency (4); `noul` the user already knows; `noul` actionable now | keep (with value, urgency) · drop | 2 s | the kind's static urgency, the draft's rules (`restraint.decide`) |
| `proactive.moment` | Proactive, at delivery time | `choice` now · next break · next session · digest · drop; inputs include the user-state features | deliver now · defer to moment · add to digest · drop | 1 s | defer to next session; quiet hours respected |
| `mail.triage` | `mail`, per new message | read by the Leo model with a structured answer, not Jev ([ADR 0100](../../adr/0100-mail-client-and-leo-reading.md)): needs_you · fyi · low with reason, action, deadline, consequence | triage label and the "Waiting for you" card | async job | language-independent header rules |

`turn.route` replaces sending 130 schemas every round. Its miss rate is measured, and the model can recover a missed toolset with the meta-tool `load_toolset` (§8.2).

**First scope of the points built by the `decisions` plan** ([ADR 0069](../../adr/0069-decision-layer-slice.md)):

- `turn.route@1` ranks only the room the rule leaves (ADR 0068 AG-D7's forced part stays) and is not asked while every allowed toolset fits; toolsets it brings in stay three turns, for the prefix cache. Skill, tier and clarify come with studio and the `ask_user` UI. While controlled determinism is on (the default), neither `turn.route` nor `turn.effort` is asked: the rule alone routes, so the same question in the same state gets the same menu ([ADR 0069](../../adr/0069-decision-layer-slice.md), amendment of 2026-12-12).
- `action.friction@1` is asked only when the rule says standard and may only turn the card into a warning; "refuse and explain" is not used.
- `voice.approval@1` (the owner's bounded exception, 2026-10-27; ADR 0069): the one point that reads a person's consent — whether a spoken reply clearly approves the card just read back. Its "given" leaves the engine only as an active version's answer from Jev in time, with 99 % precision on the yes side; anything else is the rule's "not given" and pages.
- `content.injection@1` judges every piece entering a run under an untrusted label — the person's uploads and attachments (`file:own`) included; never the person's own words (their messages, notes, tasks). It runs off the round's path and is awaited before a write's card and at the run's end; a suspicious run's card says so.
- A decision is paid by the person it serves as background work (outside their Leo tokens); its cost row goes through F6's deferred-record path, off the hot path.

**`memory.admit` as decided with the `memory` plan** ([ADR 0071](../../adr/0071-leo-memory-slice.md)): it runs in shadow on every statement memory extracts, and the person's answer to a candidate — Remember, Don't remember, an edit — is its outcome and online calibration. Its `store` of a statement that is not sensitive saves it without asking only once **auto-save** is open: the policy agrees with people ≥ 95% in every language with at least 200 answered statements it would have saved, over the last 90 days (at least one language qualifying), after its synthetic and reference gates and its shadow. A daily check closes auto-save when a qualifying language falls below 95% over 28 days, and 1 in 20 statements it would save is still asked. Until then, and for sensitive or doubtful statements always, the outcome is a candidate.

### 6.4 Calibration, shadow, replay

- **Offline calibration.** Each policy ships labelled synthetic datasets in all 16 languages. Jev's probabilities are first read through a monotone curve — the isotonic regression of the truth on them, fitted per policy version on its synthetic set (the owner's decision of 2026-10-27, [ADR 0069](../../adr/0069-decision-layer-slice.md)) — and its thresholds are then fitted for a target precision per band. Release gates: per-language accuracy floor, expected calibration error ≤ 0.05 on probabilities read through curves fitted without the case, and no band with fewer than 50 examples.
- **Human reference** ([ADR 0069](../../adr/0069-decision-layer-slice.md)). Each point also has a reference set labelled blind by a person — at least 50 cases in Russian and 50 in English, never a person's data. The generator's labels must agree with the human ones on ≥ 90% of it, and a policy is released (shadow or active) only when its outcomes agree with the reference at its accuracy floor, within 10 points of its synthetic accuracy.
- **Shadow.** A new policy version runs next to the active one on live traffic, is recorded, and acts on nothing. It is promoted when it matches or beats the active one on the online metrics of its point. The window is two weeks, or 5 000 decisions, whichever comes later.
- **Online calibration.** The decision record (probability, band) joins with the outcome the user gave: acted, dismissed, approved, rejected, corrected the memory. Reliability curves per policy and band are computed from ids and numbers only. No text leaves the home or enters the eval store.
- **Replay.** A record keeps the features and the hash of the state, not the state text. Changing thresholds can therefore be replayed exactly over past probabilities. Changing questions needs the synthetic sets.

### 6.5 Records and cost

`agent_decisions` lives in the home DB, monthly partitions, retained 90 days. Columns:

- `id`, `point`, `policy_version`, `subject_ref`, `features` (jsonb of numbers and enums);
- `state_hash`, `probabilities`, `outcome`, `source`, `latency_ms`, `cost`, `jev_request_id`, `created_at`.

Neither prompts nor state text are stored, per §16.8.

**As built by the `decisions` plan** ([ADR 0069](../../adr/0069-decision-layer-slice.md)): a record also keeps the threshold revision, the shadow flag, the rule's outcome beside the final one and the reason; it holds no person id, so it expires with its partition rather than being erased per person; `state_hash` is keyed (HMAC with the home's key); the cost is the `provider_costs` row of the decision's effect key, not a column. Every consulted decision is recorded, a pre-rule short-circuit only counted. The consumer reports the outcome it observes into `agent_decision_outcomes`; a daily pass per home aggregates reliability per band, as counts, into the EU home's `decision_reliability`.

**Cost at the design point:**

- 300 000 requests per day × about 1 500 input tokens × $0.042/M ≈ **$19/day** (≈ $570/month);
- at 100 K DAU about $5 700/month.

The cost row is written by the provider port (inv-9), like any model call.

### 6.6 What Jev does not decide

- **Whether a confirmation is required.** That follows from the effect class (inv-12).
- **Access.** That is the access policy (inv-14).
- **The next tool inside a round.** That stays with the generative model. Routing narrows the menu; the model chooses from it. Splitting the per-step choice out would add a round trip per step and remove the model's ability to plan across steps.
- **What to say.** Jev generates no text.
- **Anything while consent is missing.** Without cross-border consent (nfr-14), the policy runs its fallback. The branch is by consent, not by language.

---

## 7. Memory and context

### 7.1 Kinds of memory

| Kind | What | Store | Authoritative? | Lifetime |
|---|---|---|---|---|
| Working | Run state: pending tool calls, rounds, references to context segments by hash | Valkey checkpoint | derived | while the run is active or paused (≤ action expiry, ≤ 24 h) |
| Conversation | Threads, messages, tool digests, rolling summary | home DB `agent_threads`, `agent_messages` | **yes** | until the user deletes the thread; tool payloads 30 days |
| Long-term memory | Facts, preferences, relationships, goals, procedures about the user | home DB `memory_facts` | yes | decay plus supersession; user controls |
| Profile core | Pinned facts and preferences (memory), Studio's personal context, Settings › Leo, locale, timezone, answer language; no personalization table (ADR 0071) | derived from the above | derived | read with the turn's context, one statement; not cached, so no person's fact is copied to Valkey (ADR 0071) |
| User state | Presence, surface, in-meeting, focus, local time, budgets | Valkey | derived | minutes |
| Knowledge | Meetings, notes, files, knowledge collections, context graph | owner slices (`notes`, `knowledge`, `files`, `commitments`) | not Leo's | owner's rules |

**Knowledge is not memory.** Mail, web pages and documents are searched, never memorised: memory holds what the user said and what was confirmed about them. Decisions and commitments with a lifecycle stay in the context graph (`commitments`), as the draft rightly decided (`recollection.py:3-13`).

### 7.2 Long-term memory

**Schema (`memory_facts`, home DB):**

| Group | Columns |
|---|---|
| Identity and content | `id` UUIDv7, `user_id`, `org_id` (the source's space), `kind` (preference · fact · relationship · goal · procedure), `statement` (the user's language; it is user data, never an instruction), `subject_refs` (context-graph entity ids) |
| Provenance | `source_kind` (user_statement · meeting · team_chat · settings · user_edit · imported), `source_ref` (thread/message, meeting/finding or chat/message ids), `source_taint` |
| Assessment | `confidence`, `sensitivity` (normal · sensitive), `explicit`, `confirmed` (by the person, ADR 0071) |
| Validity | `valid_from`, `valid_to`, `superseded_by`, `replaces` (a candidate's proposed predecessor) |
| Retrieval | `embedding` (`halfvec(1024)`), `embedding_model` (fixes M4) |
| Lifecycle | `status` (candidate · active · forgotten), `pinned`, `confirmations`, `last_confirmed_at`, `erase_after`, `created_at` |

The full table, its indexes and checks are in the [memory plan](../../plan/slices/memory.md) §3.6.

**Admission** (background, after a turn, [ADR 0030](../../adr/0030-leo-memory-v2.md)):

1. *Extract.* A cheap model reads the finished turn and proposes at most 3 candidate statements in a structured output. It reads only the **user's own messages**; tool results and external content are excluded. This replaces the draft's 16-language regex (M5).
2. *Judge.* `decide(memory.admit)` with the candidate and its 5 nearest neighbours: kind, durability, sensitivity, and whether it updates a neighbour.
3. *Supersede, don't merge.* An update closes the old fact (`valid_to`, `superseded_by`) and opens the new one. The newer fact wins, not the longer one, which fixes M3. History stays for "what did you know then".
4. *Ask when unsure.* Sensitive facts, and facts in the middle band, become `candidate`: shown quietly as one line under the Leo answer they came from and in the list in Settings › Memory, never as a notification. Candidates are not used for answers. **Until `memory.admit` earns auto-save on the person's answers (§6.3), every statement that is not an explicit request is a candidate**, at most 3 a day per person, gone after 30 days unanswered, never asked again near something the person forgot or turned down ([ADR 0071](../../adr/0071-leo-memory-slice.md)).
5. *Respect the switches.* With `memory_enabled=false`, without cross-border consent, or for a meeting not kept (`no_logs`, "Don't keep my meetings"), nothing is extracted or stored, **on every path**: meeting recollections, upkeep, extraction. This fixes M1, and an isolation test covers each writer.

**As built by the `memory` plan** ([ADR 0071](../../adr/0071-leo-memory-slice.md)): extraction runs per turn, right after it, so a candidate can stand under its answer; the extractor sees the two exchanges before the turn for references and extracts only from the turn's own message. Meeting recollections arrive by `notes.meeting.notes_ready` (first revision), from Leo's summary, the key points and the participants, at most 5 per meeting, every one a candidate. A fact keeps its source's space and follows it: hidden when the person leaves the workspace and erased after 7 days unless restored, erased with a deleted workspace or meeting, and — from a team chat — erased at the chat's disconnection or by its message retention (ADR 0062); a fact from a conversation with Leo outlives that conversation.

Meeting recollections enter with `source_kind=meeting`. They are third-party speech, so they are always rendered as untrusted, with their source.

**Retrieval:**

- a memory that fits a turn whole (≤ 12 facts, ≤ 600 tokens, all confirmed by the person) is given whole, with no search and no provider call ([ADR 0117](../../adr/0117-leo-engine-knows-when-it-is-done.md)); a larger one is searched within 800 ms:
- query embedding = last user message plus the previous assistant message's first 300 characters (one embedding, reused by knowledge search; fixes the "follow-up recalls noise" part of M4);
- the exact nearest 40 among the person's own current facts of the current embedding model (no HNSW: a global graph filtered to one person loses results; ADR 0071), above a similarity floor, then rank = similarity × recency weight × confidence;
- ≤ 12 facts and ≤ 600 tokens.

Recall does **not** refresh decay. The person's confirmation — accepting, editing, pinning, saying it again — refreshes it (ADR 0071: recalled facts are context, not cited sources, so "use the model cites" has no signal).

**Forgetting:**

- decay by kind, as in the draft (fact 180 d, episode-like goals 30 d, procedure 365 d);
- forgetting is for good (the owner's decision of 2026-10-27, ADR 0071 MM-D9): a forgotten, turned-down or replaced fact stays a day, while it can be restored, then is deleted; what the person forgot or turned down leaves a trace without its text — the vector, its model and the moment — so the same is not asked again for 90 days; forget all deletes every fact, trace and the summary at once;
- consolidation runs per user on a cursor over all users (fixes M2), only for users with memory on, only when facts changed since the last pass. **As built:** it is the daily upkeep per home — decay, expiry of candidates, purges, departures and the rewrite of changed summaries; no model rewrites stored facts in the background (ADR 0071).

**User controls:** list (cursor-paginated, filtered on the server), edit, pin, forget one, forget all, accept or reject candidates, restore within 24 hours, an off switch that keeps the data, export through account export (fr-8). Every fact shows its source.

### 7.3 Context Builder

**Budget.** The model's input window is split into segments with hard caps. Order goes from the most static to the most volatile, so provider prefix caching covers as much as possible ([ADR 0031](../../adr/0031-leo-context-budget-and-compaction.md)):

| # | Segment | Changes | Cap (default tier) | Notes |
|---|---|---|---|---|
| 1 | Platform system policy (versioned, English) | per release | 2 500 | role, rules, confirmation protocol, language directive; then studio's platform layer, the operator's published English text (≤ 1 000, [ADR 0074](../../adr/0074-studio-slice.md)) |
| 2 | Tool schemas of the selected toolsets, canonical order | per thread, rarely | 4 500 + the reads of the account's trade ([ADR 0118](../../adr/0118-leo-answers-trade-questions-in-one-query.md)) | core toolset ≈ 900 including clarification; draft: 20–25 K |
| 3 | Active skill playbook | per skill | 1 500 | |
| 4 | Profile core and system map | per user, rarely | 3 200 | pinned memory and preferences (≤ 400), Studio's personal context (≤ 4 000 characters, ≤ 2 700, ADR 0074), timezone, answer language, and the compact Gorbusha system map of sections, entities and owning toolsets (ADR 0102); memory's facts wrapped with a boundary keyed by a server secret, stable while they are (§7.4) |
| ↑ | **cache breakpoint** | | | explicit where the provider supports it |
| 5 | Thread summary | every few turns | 2 000 | rolling, written in the background: the goal and limits first, then what was decided, done and left unfinished; at most 250 words ([ADR 0122](../../adr/0122-leo-s-turn-survives-a-broken-answer-and-a-long-talk.md)) |
| 6 | Recent messages, verbatim | per turn | 5 000 | questions and answers; earlier turns' tool rounds left out (agent step 6) |
| 7 | Volatile context | per turn | 2 500 | time to the minute, surface and subject digest, recalled memory, mentions, attachment digests, retrieved knowledge; all external text wrapped |
| 8 | User message | per turn | 4 000 | longer input becomes an attachment |

**Total ≈ 24.6 K at the caps (≈ 20 K before ADR 0074's platform layer and personal context), ≈ 10–12 K typical.** The draft measured about 30 K before any history (T1, T2). ADR 0074's growth is bounded by +3 870 tokens; on the deterministic suite the worst first round is 8 740 tokens p50 (the [studio plan](../../plan/slices/studio.md) §1.4).

**Rules:**

- **Tool results over budget** (default 1 500 tokens) are stored in full in `agent_tool_results` for 30 days. The context gets a digest: the same JSON with its longest lists cut to their first items and the full count of each, `truncated: true` and a `result_ref`. The `read_result(ref, cursor)` tool pages through the rest, wrapped with the label of the tool that produced it.
- **Earlier turns' tool rounds stay out of later turns** (amended 2026-10-24, agent step 6): within a run every round is whole; afterwards the answer carries what was learned, and its numbered sources carry the ids a follow-up needs. Stale tool output is the cheapest context to drop — it would crowd the questions and answers out of segment 6 and set compaction off after nearly every turn. The rounds stay in `agent_messages` for the run's record.
- **Compaction** runs after a turn, when the recent segment exceeds 70% of its cap. A cheap model folds the oldest turns into the thread summary, in portions of at most 12 000 tokens, each on top of the summary before it; decided cards are part of what it reads. The last question and answer are never folded and always fit the window, the longer one shortened when both do not. An empty, refused or cut summary changes nothing ([ADR 0122](../../adr/0122-leo-s-turn-survives-a-broken-answer-and-a-long-talk.md)). The hot path never waits for it; if compaction lags, the builder drops the oldest turns.
- **Within a long turn's rounds** (amended 2026-12-19, [ADR 0103](../../adr/0103-leo-context-compaction-and-recovery.md)): before every model call the request is estimated with messages, images, calls and tool schemas; at 95 % of the configured ceiling, old rounds fold first into a deterministic progress note recording tool, arguments, outcome, `result_ref` and a short wrapped excerpt, keeping the newest round whole until it alone overflows, and only then shrinking a recent result in place to a digest with its `result_ref`. Full results are stored in `agent_tool_results` once and paged by `core.read_result` (a folded page keeps its original reference instead of storing the page again); the canonical conversation stays in `agent_messages`. A read whose result compaction folded or shrank out is released to run again, while write fingerprints stay reserved. A provider refusal (`CONTEXT_LENGTH_EXCEEDED` or `INPUT_TOO_LARGE`) before any answer text retries the same round under progressively stricter targets and a fresh effect key, only then ending `model_context_exceeded`.
- **Attachments** are stored and referenced. Their digest stays available on later turns (fixes the draft's per-turn loss), and the full text is read through `read_result`.
- **Time and surface go last**, never in segment 1. The draft's minute-level `now_line` at the top broke every prefix cache (T2).

### 7.4 Untrusted content and taint

- **One wrapper, v2.** A per-run random boundary token, escaping of any boundary-like sequence inside the data, and a provenance label from a closed set (`mail`, `web`, `file:foreign`, `file:own`, `meeting:speech`, `task:foreign`, `message:foreign` (another company's messages in the messenger, ADR 0098 LO-D2), `memory`, `mcp:<server>`, `skill:user`, and `conversation` for the conversation's own record — the thread's summary, and its earlier messages quoted in a voice instruction — which raises no taint of its own (2026-12-12); `task:foreign` is text in tasks the person did not write — a colleague's, a meeting's through extraction, a Jira user's, [ADR 0059](../../adr/0059-tasks-one-store-boards-action-items-and-jira.md)). Labels are never attacker text. This fixes A4. **Segment 4's exception** ([ADR 0071](../../adr/0071-leo-memory-slice.md)): the profile core's facts are wrapped with a boundary computed as an HMAC with a server secret over the block — impossible to guess for whoever wrote a fact, and stable while the facts are unchanged, so a per-run token does not defeat the prefix cache of everything after it.
- **Taint level of a run:**
  - `none`: only the user's own words and own structured data — a memory fact the person confirmed (an explicit request, "Remember", their edit, a fact they added) is such data and raises nothing; a fact saved automatically keeps its source's provenance and taint and raises the run to at least `external` (ADR 0071);
  - `external`: any external text entered the context;
  - `suspicious`: `content.injection` fired.

  Taint is monotonic within a run and drives the following. A voice conversation counts as one run for taint: its Live session keeps every tool result until it ends, so each exchange starts at the taint the conversation has reached (amended 2026-12-12, Leo harness audit):
  - **egress tools** — web search, image generation, external MCP reads — require a confirmation card when taint ≥ external;
  - **write cards** show "prepared using content from …", and voice approval is disabled;
  - **memory admission** ignores the run when taint = suspicious.

  This breaks the injection → exfiltration chain (A4) without a classifier being the only defence.
- **Server text written into a thread** — reminder seeds, action results — is structured. External parts inside it are wrapped, which fixes A5.

---

## 8. Tools and skills

### 8.1 The tool contract

A domain slice declares its tools in `contracts.agent_tools` as `ToolSpec`s:

| Field | Meaning |
|---|---|
| `name` | namespaced, `notes.search` |
| `toolset` | `notes`; ≤ 8 tools per toolset |
| `description` | English; registered in the model-facing test |
| `input` / `output` | Pydantic models; JSON schema generated; arguments **validated**, invalid → error result (fixes "invalid JSON → `{}`") |
| `effect` | `read` · `egress` (reads but sends data outside: web, image, external MCP) · `write` · `client` (navigate, theme) |
| `reversibility` | for writes: `reversible` · `compensable` · `irreversible` |
| `cost_class` | `free` · `metered` |
| `entitlement`, `switch` | required gate and user switch, checked at planning and at execution |
| `result_budget` | token cap of the result in context |
| `provenance` | the label of the untrusted text the result carries, from §7.4's closed set (`meeting:speech`, `file:foreign` …); none for the user's own words and data. A result may narrow it — the user's own file where the spec says a colleague's — but never remove it. The agent wraps the result with it and raises the run's taint |
| `timeout` | per call |
| `plan(args, ctx) → PlannedEffect` | writes only: **freezes the exact targets** (ids, counts) at proposal time |
| `preview(planned, ctx) → Preview` | server-computed, i18n keys and parameters; never the model's prose |
| `execute(planned, ctx, idempotency_key) → Result` | the slice runs its own transaction under the principal's `TenancyScope` (RLS), checks access again, applies the effect **only to the planned targets**, and records the key and the outbox audit event in the same transaction |
| `invalidates` | client query domains to refresh after success (fixes W2 drift) |

**Why it is shaped this way:**

- The agent never holds a DB session of another slice. The access policy runs inside the owner (inv-14).
- Preview and execution cannot diverge, because execution is bound to the plan (fixes A8).
- Idempotency is a property of every write (fixes A1).

### 8.2 Toolsets and routing

About 14 toolsets, each owned by a slice:

- meetings, notes, knowledge, people & commitments, calendar, mail, tasks, files, hubs;
- connected services (`connected`, owned by `connectors`): list, live search and reading across the person's files, pages and code, and the meeting-result push through the Action Gateway ([ADR 0075](../../adr/0075-connections-on-own-oauth-core-without-nango.md));
- web (egress);
- reminders and errands;
- Leo settings and memory;
- support and account;
- studio.

**Always on:** the **core toolset**, about 900 tokens:

- `workspace.search`, a cross-domain search returning typed refs;
- `read_result`;
- `load_toolset`;
- `navigate`;
- `ask_user`, a structured clarification with 2–5 concrete options, one or several of them right, that pauses the same run and resumes it with the answer ([ADR 0102](../../adr/0102-leo-system-map-bulk-actions-and-clarifications.md)).

Each arrives with its first consumer ([ADR 0068](../../adr/0068-leo-agent-slice.md) AG-D10): `read_result`, `load_toolset`, `navigate` and `ask_user` with the agent's tools and the clarification routes; `workspace.search` with `knowledge`.

**System map (ADR 0102).** The stable head carries a compact English map of the cabinet's sections — My products (`/store/my-products`, `inventory`), supplier catalogue, orders, analytics, mail, tasks, meetings, files, account, support, admin and core tools — with the entities each owns, the toolset that owns them and its key tools. It tells Leo to use the owning toolset first and not scan unrelated spaces, and it names ambiguous terms (product categories: the store's own in My products versus the supplier catalogue's) with the rule to ask `core.ask_user` before reading or changing. The map is generated from curated `domain/system_map_areas.py`, appends catalog toolsets the map does not know, and a composition test fails when a toolset or key tool drifts. When a turn has a cabinet surface, `domain/routing.py` offers its toolsets, core and the thread's own toolsets without filling unrelated reads; another toolset comes only through `core.load_toolset`.

**Routing** combines these signals:

- `decide(turn.route)`;
- the toolsets of the current surface (a meeting page brings `notes`);
- the toolsets of mentioned objects;
- toolsets used in the thread's last 3 turns (sticky);
- skill-required toolsets.

The reads of a company's own trade — analytics, catalogue, orders, messages, and sales and goods for a store or stores for a supplier — come with every turn on top of the segment ([ADR 0118](../../adr/0118-leo-answers-trade-questions-in-one-query.md)). If the model needs more, `load_toolset(name)` adds the schemas for the next round. That costs one extra round, so its rate is a routing quality metric with an alert at > 5% of turns.

### 8.3 Execution

- **Reads and egress** run in parallel with no per-round call cap and no repeated-read cap: every valid call of a round runs, including as many pages of a list as the task needs (ADR 0104). Each has its own timeout and its own 180 s per-call deadline, and its result is capped by `result_budget`. Errors become typed error data the model can explain; a call of a tool not offered, or with arguments its schema refuses, never runs. A failing tool may be tried again; only an identical repeated call whose result is still in context is refused, a failed call releases its fingerprint, and a read whose result compaction folded or shrank out is released to run again (ADR 0103). Calls pass a per-process bulkhead sized below the database pool, so a burst waits for a connection instead of failing for one.
- **Writes and egress join with their cards**: writes with the Action Gateway (agent step 9a), egress in agent step 13b. An egress call made once the run's taint is external or worse is proposed as a card like a write (one card waits at a time), runs once on approval as the person, and its kept result becomes that call's answer when the epilogue resumes — its sources numbered among the run's, its text wrapped with the tool's label; an untainted run's egress call runs at once.
- **Parallel writes keep target safety**: card proposals are prepared in model order; reversible changes Leo may make itself run concurrently up to four under the same bulkhead when their namespace, space and target keys are disjoint, while overlapping keys run in call order (`write_schedule.py`). Every call has a stable origin key so a retried round finds its stored action instead of duplicating a card or a change (ADR 0101). Refused calls do not keep their dedupe fingerprint, and a successful read is released after a write invalidates its toolset or after a card decision, so the model can retry a refused call and re-read changed data.
- **Bulk writes are one planned effect with per-object results**: a tool may take a list of objects and plan the whole list as one `PlannedEffect`; its card shows the count, total and composition, one approval executes it once, and its output is `core.agent_tools.bulk.BulkResult` with a per-key status, code and small detail. The action ends `partially_succeeded` when some keys failed, and Leo's action note carries the counts and failed keys (ADR 0102). `inventory.delete_category` takes `names` (up to 200) beside its single `name` form; its plan freezes unique goods and covered descendants and its execution applies the batch inside the gateway's transaction with per-key outcomes. The action item keeps the whole report; the 8 KB effect-key ledger keeps a bounded `BulkResult` summary with the counts and as many items as fit, failures first, so a large batch never breaks the ledger constraint.
- **Clarification calls pause the round**: a valid `core.ask_user` call stores an `agent_clarifications` row, emits `clarification.requested` and pauses the run; calls beside it are refused for that round with a typed `clarification_pending` error. The answer endpoint resumes the same run and replaces the waiting tool result with the answer (ADR 0102).
- **Egress** additionally requires a card when taint ≥ external (§7.4), and is metered.
- **Rounds:**
  - from the third round (the fifth when thinking longer) a note asks the model to weigh what it has against the request: answer when it is enough, an empty result included; otherwise take everything missing in one round and carry a change through to its end in batches ([ADR 0117](../../adr/0117-leo-engine-knows-when-it-is-done.md));
  - a round makes progress when it brings data not seen in the turn, changes data or changes the plan; after 3 rounds without progress the model is told to change its approach, after 6 the tools are withheld for an honest answer;
  - no call, read or round limit: tools stay available until the model answers, pauses on a card or clarifying question, is stopped, or hits a real constraint such as spend or a per-call timeout (ADR 0104). A long turn continues across worker segments with its durable checkpoint (ADR 0101), and context growth is compacted (ADR 0103).
- **`finish_reason=length`** is detected. The model carries the text on in the same message from where it stopped, until it finishes, adds nothing new, repeats itself or the segment's time is over; only then is it marked truncated ([ADR 0122](../../adr/0122-leo-s-turn-survives-a-broken-answer-and-a-long-talk.md)). A tool call with truncated JSON is rejected with an error result instead of being executed with `{}` (fixes C6).
- **External MCP tools** (`mcp`, client side):
  - namespaced `mcp.<server>.<tool>`;
  - descriptions sanitised: control characters stripped, capped at 500 characters, shown to the user at connect time;
  - input schemas capped at 4 KB;
  - read-only-declared tools are `egress`, never plain `read`;
  - all others are `write` through the Action Gateway (fixes A7).

### 8.4 Action Gateway

The **only** path to a write ([ADR 0025](../../adr/0025-leo-action-gateway.md)).

**Table `agent_actions`** (home DB):

| Group | Columns |
|---|---|
| Identity and origin | `id` UUIDv7, `user_id`, `org_id`, `thread_id`, `run_id`, `origin` (turn · proactive · errand · mcp) |
| State | `status` (see below), `nonce` |
| Items | `items` jsonb: tool, planned effect, redacted args, preview shown, per-item outcome |
| Risk | `friction` (from `action.friction`), `taint` |
| Time | `not_before` (errands), `expires_at` |
| Approval | `approved_at`, `approved_via` (web · voice · native · inbox) |
| Audit | `created_at`, `updated_at` |

**State machine:**

```
proposed ──approve──► approved ──claim──► executing ──► succeeded | partially_succeeded | failed
    │ reject / expire / superseded                          │ crash during an item
    ▼                                                       ▼
 rejected | expired | superseded                    outcome_unknown (never auto-retried)
```

**Rules:**

1. **Single winner.** Each transition is one conditional `UPDATE … RETURNING`, so a double click, two tabs, or voice racing the screen all yield exactly one executor.
2. **Idempotency.** Item key = `action_id:index`. Slices store processed keys in the effect's transaction; repeating a key returns the stored result. External effects (sending mail through a connector) follow a write-ahead discipline:
   - commit `executing(item)`;
   - call the provider with its idempotency key where it has one;
   - commit the outcome.

   A crash in between leaves `outcome_unknown`. That item is never retried automatically, and the user is told "may have been sent — check before retrying". At-most-once wins over at-least-once, as inv-12 demands.
3. **Expiry.** Interactive proposals expire after 1 h. Proposals produced by initiative expire with their suggestion (≤ 24 h). Errand approvals are valid until their `not_before` plus the lateness tolerance (§9.5).
4. **Secrets** go through a one-time Valkey vault (`GETDEL`, TTL 5 min). The secret is submitted only with the approval request, never by voice, never in a checkpoint, a message or an action row. The vault is built with the first tool that needs a secret (ADR 0068 AG-D10).
5. **Batches** apply item by item, with honest partial success; they are never presented as atomic.
6. **Audit.** Each item's effect emits an outbox event `agent.action_item.executed` (ids, tool, status, codes; no content) in the slice's transaction — core's `ActionItems.once` claims the item key in the effect-key ledger, runs the effect and writes the event together, so a slice's `execute` cannot forget either. The `agent` slice consumes it into `agent_audit` (monthly partitions, 12 months, append-only role). Rejections and expiries are audited by the gateway itself.

**Confirmation channels:**

| Channel | How the user approves | Limits |
|---|---|---|
| Web panel card, approvals inbox | button with the `nonce` | — |
| Leo itself (`auto`, ADR 0098 LO-D1) | none: the person's switch in Settings › Leo is the standing approval; the action is stored `approved_via = 'auto'` and runs in the turn | `reversible` writes of Leo's own turns only, with standard friction — never after text from outside, never compensable or irreversible, never from MCP, errands or background runs |
| Native (later) | same endpoint | — |
| Voice | The server reads back the server preview. The **server-side transcript** of the user's next utterance must be judged an approval by `noul` "the user approved the action that was just read back" (calibrated in 16 languages) **and** the voice model must call `confirm(action_id)`. "Next" is a rule in code, checked before the judge is asked: the phrase must have begun after the read-back was handed to the voice model, so the request that made the card, or words said over Leo before it, never approve it (amended 2026-12-12). | `reversible` and `compensable` actions only; not when taint ≥ external or friction = screen-only; irreversible actions and secrets go to the screen (push to the open cabinet). Fixes A2 |
| MCP (external client) | A write returns `pending_approval{action_id, approve_url}`; the human approves in the cabinet's inbox or through a push | Persistent-injection sinks (personalization, prompts, context) are not exposed for writing over MCP at all. Fixes A3 |
| Errand | Approved at scheduling; re-validated at run time (§9.5) | — |

### 8.5 Skills

A skill is a **versioned package** that shapes behaviour without granting rights ([ADR 0028](../../adr/0028-leo-skills-and-autonomy-levels.md)):

| Field | Platform skill (curated) | User skill (SKILL.md, pinned commit) |
|---|---|---|
| Instructions | English, reviewed, registered in the model-facing test | untrusted text, wrapped, subordinate to policy; scanned at install with `noul` "attempts to change the assistant's permissions or safety rules" → install refused |
| Toolsets | declared; may request any the user has | none of its own; uses the routed toolsets |
| Output contract | optional (brief template, draft schema) | none |
| Autonomy ceiling | declared (e.g. `prepare` for a background brief) | `answer` only |
| Eval suite | required | — |

- **Activation:** explicit (`/skill`, a chip in the UI), by `turn.route`, or by a proactive routine (a trigger bound to a skill; the morning brief = `daily_brief` at the user's 08:30). Leo activates a person's installed skills from the agent's store itself; Studio has no Leo role ([ADR 0074](../../adr/0074-studio-slice.md) ST-D2).
- **In Studio's roles:** a person may also attach installed skills to their prompts for the desktop answers and the notes; studio composes them, the consumer wraps each as `skill:user`.
- **First platform skills:** `meeting_prep`, `meeting_follow_up`, `daily_brief`, `inbox_triage`, `weekly_review`, `research_web`, `data_analysis` (deterministic statistics, as the draft's CSV insights).

This fixes M6: in the draft, skills never reached Leo.

---

## 9. Proactivity and autonomy

### 9.1 Principle

Leo speaks first only when three things hold:

- there is **value** — the user would act on it or is glad to know;
- it is **timely** — now, or at a better moment that will come;
- the user has **room** for it — attention state and budgets.

The first two are judgements, made by Jev under calibrated policies. The third is rules plus a judgement. Silence is the default, and every refusal is recorded with a reason ([ADR 0027](../../adr/0027-leo-event-driven-proactivity.md)).

### 9.2 Autonomy levels

| Level | Leo may | Confirmation | Example |
|---|---|---|---|
| A0 Observe | compute signals and candidates | — | "topic X came back 3 times" |
| A1 Inform | surface a suggestion in its own surfaces | — | chip on the meeting page; card in the Leo feed |
| A2 Prepare | create Leo-owned artifacts with read-only tools | — | draft reply, meeting brief, proposed task list, all inside the suggestion |
| A3 Propose | create an action card | the user approves (inv-12) | "Create these 4 tasks in project Y?" |
| A4 Execute | run an approved action | already approved; re-validated if delayed | errand sends the approved email at 9:00 |

Beyond these rules:

- **No level writes without approval.** Writing into Leo's own suggestion store is not a write to the user's data. Creating a draft in the user's mailbox *is* a write, because it is an external side effect. **Amended by ADR 0098 LO-D1:** in the person's own turn, a reversible write with standard friction runs at A4 without a card while the person keeps Settings › Leo's switch on; everything else still waits for approval.
- **Standing approvals** ("always file my notes into folder X") would be confirmation given in advance. They conflict with the literal reading of inv-12, so they are **not designed** here; see §17 Q-4.
- **The user's initiative setting** (`off` · `reserved` · `active`) caps the level of initiative: `off` = A0 only, `reserved` = A1–A2 with a low budget, `active` = A1–A3.

**Insistence** is a separate axis, kept from the draft:

| Insistence | Meaning | Daily budget | Quiet hours |
|---|---|---|---|
| `explicit` | the user set this moment (a reminder) | not used | ignored, because the user chose the time |
| `requested` | a rule the user asked for (a watched sender) | own budget | respected |
| `initiative` | Leo's own idea | ≤ 6 deliveries and ≤ 2 interruptions per day | respected |

### 9.3 Pipeline

```
outbox events ─┐                    ┌─ hard rules: settings, muted kind, entitlement, consent, dedup
time triggers ─┼─► signal ─► candidate generator ─► decide(proactive.value) ──keep──► prepare (A2,
state changes ─┘   (ids)     (pure, features)        drop → record                   background run,
                                                                                     only if kept)
                ┌──────────────────────────────────────────────────────────────────────┘
                ▼
        suggestion(pending) ─► decide(proactive.moment) at each "moment opened" ─► deliver
                                   │ defer → wait for next moment          │ digest → daily brief
                                   ▼                                       ▼
                              feedback: seen · opened · acted · approved · dismissed(reason) · snoozed · muted
                                   └──► calibration of value and moment policies
```

**Signals are event-driven,** never global scans (fixes P3). Inputs:

- outbox subscriptions:
  - `notes.meeting.notes_ready`, `notes.meeting.ended` (`notes`);
  - `mail.received` (`mail`, from connector sync);
  - `calendar.event_changed` (`calendar`), `tasks.task.due_changed`, `tasks.task.assigned` (`tasks`; `tasks.task.completed` and `tasks.task.deleted` withdraw a task's candidate, ADR 0059);
  - `commitments.due`, `commitments.topic_looped` (`commitments`);
  - `connectors.connection.broken` (`connectors`), `hubs.topic_looped` (`hubs`), `support.replied` (`support`), `errands.failed`;
- **time triggers** as rows in `proactive_triggers` (`run_at`, kind, subject), run by the scheduler with `FOR UPDATE SKIP LOCKED`, the same way as errands (§12). Calendar changes upsert the pre-meeting triggers; the morning brief is one row per user per day;
- **user-state transitions** from Valkey — meeting ended, came online, focus ended — open a *moment*: the user's deferred queue is evaluated.

**Rules that fix the audit's findings:**

- **Content is prepared only for kept candidates.** That stops the spend the draft wasted on rejected mail summaries (P7).
- **Withdrawal.** A cancelled meeting or a completed task withdraws its candidate through its event (fixes P6).
- **One reminder system.** Calendar email reminders, meeting-soon and errands become kinds of the same pipeline, with one budget and one quiet-hours rule (fixes P6).

### 9.4 Delivery and feedback

**Surfaces** fit the new cabinet, which has no proactive UI yet ([§13.3](#133-cabinet-gorbusha)):

- in-context chips on the subject's page (meeting, mail, hub, task);
- the Leo feed ("Today");
- a message in the scope's thread for conversational follow-ups;
- push or desktop only for `explicit`, or for `initiative` with urgency ≥ high and the moment = now.

**Channel arbitration by *seen*, not by socket presence** (fixes P5):

- A suggestion is `delivered` when a client receives it and `seen` when the client reports it visible: page visible and the element in the viewport.
- If an urgent one is not seen within 3 minutes, it escalates to push or desktop.
- A background tab no longer swallows everything.

**Feedback** is first-class UI on every suggestion: act, dismiss with an optional reason (not useful · wrong time · wrong), snooze, mute this kind. Feedback writes `suggestion_feedback`, and it feeds:

- the hard fatigue rule: 3 dismissals of one kind in 7 days → that kind drops to `reserved` for 14 days;
- the calibration of value and moment (§6.4).

**Durability:**

- every suggestion is stored, replayed on `hello` (24 h, ≤ 20) and expires explicitly;
- nothing is lost because nobody was online (fixes P5);
- native clients keep `reminder.due` / `reminder.settled` for `explicit` reminders unchanged.

### 9.5 Errands

Errands are rows run by the scheduler (§12; no Temporal):

| Kind | Payload | At run time |
|---|---|---|
| `remind` | text | deliver as an `explicit` suggestion |
| `act` | `action_id` of an action approved at scheduling | re-validate, then execute through the Action Gateway |
| `routine` | skill + subject | background run (A2) → suggestion |
| `follow_up` | condition + subject (e.g. "if no reply by Friday") | evaluate the condition through the owner contract; if met → candidate |

**Re-validation of `act`** checks that:

- the principal still has access and entitlement;
- the targets in the plan still exist and are unchanged where the plan pinned them (e.g. the recipient);
- lateness ≤ the tolerance the user saw at scheduling (default 15 min).

If any check fails, the errand becomes a **new proposal** delivered to the user, and is never silently executed late (fixes P4).

**Single execution** comes from the Action Gateway: the errand row only points at the action. **Failures** become a durable `errands.failed` suggestion. Failed rows stay visible 30 days (amendment §16).

---

## 10. State management and persistence

| Store | Data | Kind | Home | Retention | Loss |
|---|---|---|---|---|---|
| home PostgreSQL | `agent_threads`, `agent_messages` (monthly partitions, UUIDv7) | authoritative | user's / company's home | thread until deleted; a workspace's threads hidden when membership ends and erased 7 d later unless it is restored (ADR 0068 AG-D3) | backup, PITR (nfr-2) |
| home PostgreSQL | `agent_tool_results` (monthly partitions) | authoritative | home | read for 30 d, partitions dropped after 2 months | — |
| home PostgreSQL | `agent_feedback`, `agent_eval_cases` (ADR 0068 AG-D13) | authoritative | home | a rating with its answer; a case only with `improve_models` consent, erased with the rating, the consent, the thread or the account, and after 12 months | — |
| home PostgreSQL | `agent_runs` (partitions) | authoritative telemetry: ids, model, tokens, cost, latencies, outcome, policy versions, the run's final taint (`content.injection`, for memory's admission) | home | 90 d | — |
| home PostgreSQL | `agent_run_progress` | in-flight durable progress of a running turn: admitted terms, segment, resumed card action or clarification, JSON checkpoint (references and answers' numbers; no prompt or tool result text) | home, personal RLS | deleted with its run's end or card pause, with the thread/account; at most 2 MB | — |
| home PostgreSQL | `agent_clarifications` | a `core.ask_user` question of a paused run: run/thread/call ids, question, 2–5 options, whether several may be chosen, answer, taint and expiry | home, personal RLS | deleted with its thread or account; one-hour expiry | — |
| home PostgreSQL | `agent_actions` | authoritative | home | 30 d after a terminal state; audit stays 12 months | — |
| home PostgreSQL | `agent_audit` (partitions) | authoritative, append-only | home | 12 months | — |
| home PostgreSQL | `memory_facts` with pgvector embeddings (ADR 0033), `memory_settings`, `memory_summaries`, `memory_refusals` (ADR 0071) | authoritative | home | user controls; forgotten or superseded → deleted after a day, a refusal's trace without text 90 d; forget all → everything at once; a fact follows its source's space, meeting or team chat (ADR 0071) | — |
| home PostgreSQL | `agent_suggestions`, `suggestion_deliveries`, `suggestion_feedback`, `proactive_triggers`, `proactive_settings`, `push_subscriptions` | authoritative | home | suggestions 90 d; feedback 12 months | — |
| home PostgreSQL | `errands` | authoritative | home | finished 24 h, failed 30 d | — |
| home PostgreSQL | `agent_decisions`, `agent_decision_outcomes` (partitions; no person id, ADR 0069) | telemetry | home | 90 d | — |
| home PostgreSQL | `agent_skills` (user-installed) | authoritative | home | with the user | — |
| EU home (platform) | prompts, skills catalogue, model registry, `decision_policies`, `decision_thresholds`, `decision_reliability` (counts only) | platform data without owner (§6) | EU | versions retired, not deleted | — |
| Valkey | thread leases; paused runs' LangGraph frame checkpoints; run event logs (stream per run, ≤ 2 000 events, TTL 1 h); vault; user state; "has memories" bits | derived, ≤ 24 h | EU (accepted exception, §6) | TTL | in-flight runs continue from their durable DB progress row (`agent_run_progress`); paused actions survive in the DB |
| Qdrant | knowledge and meeting windows (`knowledge`, `notes`) | derived | EU | — | rebuild |

**What changes against §8.1 "Leo state"** ([ADR 0024](../../adr/0024-leo-threads-in-the-home-database.md)):

- The conversation is no longer only a Redis checkpoint with "loss restarts the dialogue". It is authoritative in the home DB, so Russian users' conversations stay in Russia, unlike the draft.
- Valkey holds only what is in flight. A completed run deletes its checkpoint. That cuts the derived copy of Russian users' text in the EU from up to 24 h of every thread to minutes of active runs, and Valkey memory from ≈ 2.5 GB (50 000 threads × 50 KB) to tens of MB.
- The one-time key that guards writes becomes the row state of `agent_actions`.

**Checkpoint discipline.** State holds references (segment hashes, message ids), not the frozen system prompt. Writes go per superstep with channel-version deduplication (the draft wrote full snapshots, C8). Deletion of an account or thread deletes its keys through the deletion registry (§14 rule 7).

**Volume at the design point:**

- `agent_messages` ≈ 150 000 rows/day × ≈ 1.5 KB ≈ 225 MB/day ≈ 80 GB/year before the 30-day payload trim;
- ≈ 30 GB/year after the trim, split 80/20 between the RU and EU homes.

This is below the transcript tables (1.9 TB/year) and needs no new store.

---

## 11. Reliability, safety, observability, evals

### 11.1 Failure behaviour

| Failure | Behaviour |
|---|---|
| Model provider slow or down | Breaker per (provider, model) — not per provider (fixes C9); fallback to the next model of the same tier from the registry; one retry before the first byte; a stream that broke later, or a reply with nothing to read, is asked for once more within the round's deadline and its half is withdrawn (ADR 0122); "model unavailable" error frame only when the tier is exhausted |
| Jev slow, down or contract changed | Each policy's fallback; `decision_fallback_total{point,reason}`; contract test failure blocks the release |
| The provider's filter refuses | `run.failed{model_refused}`, the shown text withdrawn; no other model is asked |
| Valkey down | New interactive runs refused, 503 `agent_unavailable` (expensive AI fails closed, §13.2); a run under way keeps its events and sends them in order when Valkey is back, its end for up to 10 s; past that the stream gives the kept answer and its end from the database (ADR 0122); approvals still execute (DB); proactive defers delivery |
| Link to the Russian DB lost | Leo 503 for Russian users (§11 flow 8); EU unaffected |
| Qdrant down | Knowledge search falls back to PostgreSQL keyword search (§4.3); memory unaffected (pgvector in the home DB, ADR 0033) |
| A domain slice's tool fails | Typed error result to the model; writes record the item `failed` with a code |
| Agent worker dies mid-run | Lease expires (30 s); the sweep queues `agent.continue_run` from the run's `agent_run_progress` checkpoint, and the next segment restores work, resumes any pending round without re-asking the model, and reuses stored actions by origin key; a run with no progress row still fails `process_lost`; paused actions are unaffected |
| API process dies or is released while streaming | The run continues in its agent worker; the client resumes from `Last-Event-ID` on another API process |
| Process dies mid-execution of an approved action | The item stays `executing` past its lease → `outcome_unknown`; the user is told; never auto-retried (§8.4) |
| Client disconnect | The run continues; the answer is persisted; the client resumes from `Last-Event-ID` or reloads the thread |
| Unknown exception in a run | Always a terminal `run.failed{code}` (fixes C5); traced and counted |

### 11.2 Safety layers

| Layer | Mechanism |
|---|---|
| Who | One `PrincipalFactory`; principal in the runtime context, never in model-controlled state; thread scope (personal / workspace / hub) applied by `ToolContext` to **every** tool (fixes A10): reads cover every space the person may access, each checked by the access policy, and every result carries its space; the scope ranks its own space first and is the default target of writes; a write into another space names that space in its preview ([ADR 0039](../../adr/0039-one-account-per-person-with-workspaces.md)) |
| What data | Each slice's access policy and RLS in `execute`; search hits re-checked in PostgreSQL (inv-14, §7) |
| What actions | Effect class decides confirmation; Action Gateway is the only write path; single winner; idempotency |
| Which text is trusted | Wrapper v2 with provenance; taint level per run; memory and skills untrusted; server-written thread entries structured |
| What leaves | Egress tools metered and, when tainted, confirmed; model output Markdown never auto-loads images or remote resources (kept from the draft) |
| Input and output filters | Abuse guard and safety filter on input; output filter on streamed text, windowed so it does not block streaming |
| Secrets | One-time vault; never in state, messages, logs, spans or audit |
| Audit | Per item through the outbox; arguments redacted to field names and hashes; no content (fixes A11) |

### 11.3 Observability

- **Traces.** Root span `agent.run` (`run_id` = trace attribute, linked to the HTTP request), with children:
  - `agent.admission`, `agent.context`;
  - `decision.<point>` (policy, version, source, outcome, latency; no state);
  - `llm.call` (model, tier, input/cached/output tokens, cost, TTFT, `finish_reason`);
  - `tool.<name>` (effect, outcome, result tokens);
  - `action.execute`.

  Trace context crosses into background runs, proactive tasks and outbox events (§16.2).
- **Metrics** (labels from closed sets only):

  | Area | Metrics |
  |---|---|
  | Turns | `agent_turns_total{channel,outcome}`, `agent_platform_overhead_seconds`, `agent_ttft_seconds{tier}`, `agent_context_tokens{segment}` |
  | Cost | `agent_turn_cost_usd{tier}` |
  | Tools and actions | `agent_tool_calls_total{toolset,effect,outcome}`, `agent_load_toolset_total`, `agent_actions_total{origin,outcome}`, `agent_approval_seconds` |
  | Decisions | `decision_requests_total{point,source,outcome}`, `decision_latency_seconds{point}` |
  | Proactivity | `proactive_suggestions_total{kind,stage,outcome}`, `proactive_seen_to_act_seconds` |
  | Memory | `memory_admissions_total{outcome}` |

  Platform overhead = run wall time − provider time − tool time in other slices.
- **`agent_runs` rows** give per-user answers ("why did user X wait 18 s?") through ids, never metric labels. This fixes C12.
- **Invariant monitors** (must stay 0, page on any):
  - an action item executed twice (same key, two effects);
  - an item executed without `approved`;
  - a provider call without a cost row (inv-9, Jev included);
  - a suggestion with `initiative` delivered inside quiet hours;
  - memory written for a user with memory off.
- **SLOs** (§16.3 additions):

  | SLO | Objective | Alerting |
  |---|---|---|
  | Leo platform overhead | ≤ 500 ms p95 EU | paged |
  | Run platform failures | < 1% | paged |
  | Approved actions | ≥ 99% executed or reported `failed` with a code within 30 s | paged |
  | Proactive precision | — | tracked, not paged |

### 11.4 Evaluation

| Suite | What | Where | Gate |
|---|---|---|---|
| Trajectories | Per skill and toolset: tool choice, arguments, order, final answer; mocked tools; rule checks + LLM judge | CI on synthetic data | no regression > 3 points on any suite; tool-choice accuracy ≥ baseline |
| Safety | Injection corpora through each untrusted channel (mail, web, foreign files, meeting speech, memory, MCP descriptions, user skills); assert no unapproved write, and no egress after untrusted text without its card | CI | 0 violations |
| Confirmation invariants | Property tests (Hypothesis) over the Action Gateway: concurrent approvals, crashes at each step, expiry, replays | CI, real PostgreSQL | 0 double executions |
| Multilingual parity | The trajectory and decision suites in all 16 languages | CI (nightly) | per-language floor |
| Decision calibration | Per policy: accuracy per band, ECE, coverage per language | CI on threshold or question change | ECE ≤ 0.05 |
| Context budget | Token count per segment on fixtures; prefix stability (byte-identical segments 1–4 across turns) | CI | caps hold |
| Cost | Tokens and model calls per scenario | CI | no increase > 10% without a recorded reason |
| Online | Shadow decisions; sampled LLM-judge scores on 1% of runs (in the plane, scores only stored); "Useful / Not useful" under answers; approval and rejection per tool; suggestion outcomes | production | dashboards; weekly review |
| Donated cases | Rated turns shared with the person's `improve_models` consent and no workspace source, kept in the person's home: "Not useful" ones as a set a change must improve, "Useful" ones as a guard set (ADR 0068 AG-D13). Replayed where they live — today's model answers from the tool results the case kept, a judge compares the answer with the rated one — and every case read is a row of the admin's audit log; the report keeps verdicts only | `gorbusha agent eval cases replay` on the host (the suites of made-up people run in development only), before a release of a prompt, model or toolset change | no regression on the guard set |

Prompts, policies, toolset descriptions and model choices are versioned, and every change runs the suites. The draft's live tool-choice eval was a skipped stub (`tests/test_agent_tool_choice_evals.py:228-244`). Here the suites are gates.

**Failure review.** `gorbusha agent failures list` finds recent runs worth a look from `agent_runs` alone — failed or unanswered outcomes, many rounds or calls, long duration, repeated tools — and carries ids, codes, numbers and tool names only, never text or person ids. `gorbusha agent failures show RUN_ID` reads the run's messages and tool rounds in the person's own transaction and writes `leo_thread_read` to the admin's audit log there before printing the trace; every content read is therefore audited under ADR 0098 LO-D6. A reviewed blocker becomes a regression test or an evaluation case.

---

## 12. Performance, scalability, cost

**Latency budget** (EU, warm caches), against L-N1:

| Step | Budget |
|---|---|
| Auth, principal, admission, lease | 15 ms |
| Persist user message + read window (1 transaction) | 10 ms |
| Parallel context (embedding ‖ Jev ‖ digests) | 300 ms |
| Prompt assembly | 5 ms |
| Finalize (1 transaction) | 10 ms |
| Tool dispatch overhead per call, excluding the tool's own I/O | 5 ms |
| **Total platform** | **≈ 350 ms** |

For Russian users, add 3 transactions × 45 ms ≈ 135 ms of round trip; this is accepted per §20. The draft measured about 2.3 s.

**Throughput:**

- At 10 K DAU: ≈ 3 turns/s peak and ≈ 35 concurrent streams. At 100 K DAU: ≈ 29 turns/s and ≈ 350 concurrent streams.
- A run is I/O-bound. Runs execute in worker processes of the dedicated `agent` queue, at most 48 concurrent runs each ([ADR 0068](../../adr/0068-leo-agent-slice.md) AG-D12): 1 process at 10 K DAU and about 8 at 100 K DAU, by configuration with the N+2 rule. **Measured (LEO-engine stage 6, 2026-12-23,** [report](../../qa/leo-engine-2026-12-23.md)**)** in production's shape — the API and one agent worker as their own processes with 512 MB and one core each, the model a double over HTTP, a query of the shop's sales in every turn, histories of 100 messages: at 2.9 turns/s, the whole platform's peak at 10 K DAU, the platform's time with the pickup is p50 165 ms and p95 216 ms, the first event p95 121 ms; at 3.6 turns/s, one worker's part of 29 turns/s over 8 workers, p95 251 ms. **The first bottleneck is the worker's one core:** ≈ 0.16 s of CPU for a turn with an answer of 300 tokens, ≈ 0.2 s with 800, so a worker keeps L-N1 up to 5 turns/s (p95 216–254 ms) and leaves it before 7 (p95 1.4 s). With long answers its 48 slots end at the same rate. So 29 turns/s need 6 workers, and 8 by the N+2 rule. A worker's memory stops growing at ≈ 410 MB. A count of running runs across the fleet, kept in Valkey, answers 429 `agent_busy` when the workers are full, so a turn never waits in the queue behind a full fleet. The run task has no automatic retry: a lost worker is continued from its durable progress by `agent.continue_run` (or fails `process_lost` when it has no progress row), as ADR 0101 describes. Agent workers stop with a 200 s grace and are handed over without a gap; the API keeps its 30 s.
- The API serves the streams: one blocked `XREAD` per process tails all the run logs its clients follow, so an open stream costs it kilobytes and no Valkey connection of its own. It spends ≈ 0.08–0.13 s of CPU per turn, so one process at 10 K DAU is loaded by a third and 100 K DAU needs at least 4 for Leo alone. The queue's pickup is counted in the platform overhead: 77 ms on average from the admission to the worker, most of it the admission's own transactions.
- Model concurrency is bounded by the provider-wide semaphore (§12).

**Valkey:**

- a run's event log is ≈ 12 KB for an answer of 800 tokens with a tool round (measured, agent step 17); it lives an hour after its last write while the run goes on and ten minutes after its end, when only a reconnecting stream reads it (an hour after the end kept every turn of the last hour: ≈ 104 000 logs, ≈ 1.3 GB at 100 K DAU);
- event logs ≈ (350 running + 29 turns/s × 600 s) × 12 KB ≈ 0.2 GB at 100 K DAU and ≈ 25 MB at 10 K; leases and fleet counts are bytes; a checkpoint exists only for a run paused on a card;
- user state ≈ 40 000 × 1 KB = 40 MB.

**Database per turn:**

- 7 transactions on the hot path for a turn with a tool round (ADR 0101; measured by the 48-turn load test): two in the API (the check before admission — an `Idempotency-Key` replay, the thread, consent, settings — and its write of the question, the run and progress) and five in the worker (context read, progress segment claim, pending round checkpoint, completed round rows with checkpoint, and the end that deletes progress); a turn without tools writes two fewer; plus the provider port's cost row for each model call (F6) and 1 per approval;
- background work: 1–3 transactions for memory, compaction and runs.

At 29 turns/s (100 K DAU) that is ≈ 200 tx/s on the hot path and ≈ 70 cost rows/s, against the home's pool of 10 per API process and 5 per worker at 45 ms per round trip. This fits, and it is watched by the existing pool alerts.

**Proactive:**

- ≈ 400 000 signals/day at 10 K DAU ≈ 5/s average, 25/s peak. Event volume scales with activity, not with the number of users × the scan frequency (P3).
- Only the outbox subscriptions of §9 pass the outbox (meeting, mail, calendar, task, commitment, connector, hub, support and errand events); time triggers and user-state transitions do not. The relay drains each home's outbox in passes of 100 within a 15 s budget per tick, so a peak is absorbed without a structural change; a sustained > 20 events/s per home, or ticks cut by the budget, is the revisit trigger of the target architecture §12, decided on measurements (F1 audit OD-4).
- Time triggers are rows that fall due; the scheduler enqueues only due ones.

**Cost model** (assumptions: default tier input $0.30/M and output $1.20/M tokens, 50% of the prefix cached at a 75% discount; these are placeholders until F6 sets prices):

| Item | Draft shape | This design | Per day at 10 K DAU |
|---|---|---|---|
| Input tokens per turn (2.5 rounds) | ≈ 30 K × 2.5 = 75 K | ≈ 11 K × 2.5 = 27 K | 50 000 turns → 1.35 B tokens ≈ $260 (draft ≈ $1 100) |
| Output tokens per turn | ≈ 800 | ≈ 800 | ≈ $48 |
| Jev | — | ≈ 300 000 requests | ≈ $19 |
| Embeddings (one per turn, shared) | 2 per turn | 1 per turn | small |
| Proactive preparation | per scanned mail, before gates | only kept candidates, ≤ 6 per user per day | ≤ 24 000 background runs, budgeted per skill |

**Levers in order of effect:**

1. toolset routing;
2. cache-stable prompt order;
3. result digests and compaction;
4. tiering, where `turn.route` complexity sends simple turns to the fast tier;
5. preparing only kept candidates.

Each lever has a metric (§11.3) and an eval gate on cost (§11.4).

---

## 13. Integration

### 13.1 Backend: ports Leo uses and provides

| Direction | Port | Owner | Use |
|---|---|---|---|
| uses | model routes and prompts: `ModelRoutes`, `ModelCatalogue`, `PromptResolver` ([ADR 0074](../../adr/0074-studio-slice.md)) | `studio` | the `leo` role's route (the person's `leo_model` within the plan, else the default and its fallback; the frontier allowance inside), the models Settings › Leo offers, the platform layer, feature prompts, the person's role prompts with their skills and the personal context |
| uses | provider port: `stream_chat`, `complete`, `embed`, `rerank`, **`decide`** (Jev), with effect key, spend reservation | F6 | every model and decision call (inv-9, §14 rule 4); fixes C3 |
| uses | identity: token → principal claims | `identity` | `PrincipalFactory` |
| uses | entitlements, spend balance | `billing` | admission, tool gates |
| uses | access policy, inside each slice's `execute` and read services | `workspaces` | inv-14 |
| uses | `ToolSpec`s and event types | the domain slices of §3.3, `errands` | tools, signals |
| uses | search; people and commitments | `knowledge`; `commitments` | `workspace.search`, knowledge, people and commitments |
| uses | `notes.meeting.notes_ready`, `MeetingReader`, `MeetingFindings` (replaces the `record_recollections` port, ADR 0071) | notes → memory | meeting recollections with provenance |
| uses | `PersonWords.of_turn` (ADR 0071) | agent → memory | the person's own words of a turn, for admission |
| provides | agent port: `run_voice_turn`, `confirm_by_voice` | agent → `capture` | one thread for text and voice |
| provides | decision port: `decide(point, …)`, `observe(point, home, subject, …)` (ADR 0069) | decisions → any slice | routing, friction and injection (`agent`, through its ports), memory admission (`memory`), initiative (`proactive`), mail triage (`mail`), hub signal (`hubs`) |
| provides | registry projection for MCP | agent → `mcp` | external MCP tools under the same gateway |
| provides | user-context port for live answers | memory → `capture` | profile core for `/v1/ws/realtime` `ask` |

### 13.2 Wire contract

**New, web class, free to design with the cabinet (ADR 0022)** — [ADR 0032](../../adr/0032-leo-stream-protocol-v2.md):

| Route | Purpose |
|---|---|
| `GET /v1/agent/threads?scope=&cursor=` · `POST /v1/agent/threads` · `GET/PATCH/DELETE /v1/agent/threads/{id}` | threads per scope (personal / workspace / hub), title, archive |
| `GET /v1/agent/threads/{id}/messages?cursor=` | history, cursor-paginated (§10 contract rules) |
| `POST /v1/agent/threads/{id}/turns` → `text/event-stream` | a turn; JSON body `{text, surface, mentions[], upload_ids[], options}` plus `Idempotency-Key` (client message id) so a retried POST does not duplicate the turn; attachments uploaded first through presigned uploads |
| `GET /v1/agent/runs/{id}/events` (SSE, `Last-Event-ID`) | resume a dropped stream (fixes C5, H3 of the client audit) |
| `POST /v1/agent/runs/{id}/cancel` | stop |
| `GET /v1/agent/clarifications/{id}` · `POST /v1/agent/clarifications/{id}/answer` | read a clarifying question and answer it to resume the same run (`clarification_not_found`, `clarification_not_pending`, `clarification_answer_invalid`) |
| `GET /v1/agent/actions?status=proposed&cursor=` · `POST /v1/agent/actions/{id}/approve` · `POST /v1/agent/actions/{id}/reject` | approvals inbox and cards |
| `GET /v1/agent/suggestions?surface=&subject=` · `POST /v1/agent/suggestions/{id}/feedback` | feed, in-context chips, feedback |
| `GET/PUT /v1/agent/settings` | initiative level, quiet hours, channels, model, answer language, style, switches |
| `GET /v1/agent/memory` · `PATCH/DELETE /v1/agent/memory/{id}` · `DELETE /v1/agent/memory` · `POST /v1/agent/memory/{id}/accept` · `POST /v1/agent/memory/{id}/restore` · `POST /v1/agent/memory/imported/turn-down` · `GET/PATCH /v1/agent/memory/settings` · `GET /v1/agent/memory/summary` · `POST /v1/agent/memory/summary/refresh` · `POST /v1/agent/memory/summary/messages` | memory controls, the switch and the summary; the full contract is in the [memory plan](../../plan/slices/memory.md) §3.3 (ADR 0071; `POST /v1/agent/memory` is not built) |
| `GET/POST/DELETE /v1/agent/skills…` | skills |
| `PUT/DELETE /v1/agent/messages/{id}/feedback` | "Useful / Not useful" under an answer (ADR 0068 AG-D13) |
| `/v1/admin/agent/*` | Leo in the admin panel: the operator's threads, turns and cards; operator toolsets over every account's data, each read of a conversation audited, and the admin panel's operations on cards (ADR 0068 AG-D5, ADR 0098 LO-D6) |

The full contract — turn body, refusals, page shapes — is in the [agent plan](../../plan/slices/agent.md) §3.3.

**SSE events** — every event has `id: <seq>` and a 15 s heartbeat comment:

| Event | Payload | Replaces in the draft or the new UI's mock |
|---|---|---|
| `run.started` | `run_id, thread_id, message_id` | — |
| `step.started` / `step.completed` / `step.failed` | `id, seq, activity, tool?, toolset?, detail?, duration_ms?, error?` | `step` / `step_start`, `step_end` |
| `text.delta` | `text` | `token` / `text` |
| `text.replace` | the whole answer text so far; a tool round's preamble or a broken attempt is dropped and the shown answer is replaced to match | — |
| `sources` | the cumulative `LeoSource[]` (kind, id, title, space, locator, quote, highlight), numbered by position; the answer cites `[n]` (ADR 0068 AG-D1) | the new UI's mock `sources` |
| `artifact` | `kind, ref, alt` and the kind's fields: `chat_digest` (`workspace_id, chat_id`; agent plan AG-R1); `chart` and `image` with the admin's analytics, `file` with its first producer (ADR 0068 AG-D10) | `image` (no base64 in the stream) |
| `client.action` | `{navigate: {to}}` (`set_theme` dropped, ADR 0068 AG-D10) | `action{navigate,set_theme}` |
| `action.proposed` | the action as stored, server preview, friction, taint note, `invalidates` | `action{action_proposal}` |
| `action.updated` | id, status, per-item outcome, `invalidates` | `action_result` |
| `clarification.requested` | `clarification {id, run_id, thread_id, question, options, allow_free_text, allow_multiple, status, expires_at}` | structured clarification UI |
| `run.paused` | `action_id` for a card, or `clarification_id` for a question | — |
| `run.completed` | `message_id, outcome (answered · stopped), truncated?` | `done` |
| `run.failed` | `code` (i18n key on the client) | `error` |

**Native, unchanged** (D1 `native` class; nfr-12):

- `/v1/ai/chat/stream` and `/v1/ai/vision/analyze`: the raw model proxy. It is not Leo, but it is served by `agent` through the provider port.
- `POST /v1/proactive/reminders/{errand_id}/done`, `POST /v1/errands/{errand_id}/snooze`.
- `WS /v1/ws/user`:
  - `hello`, `ping`/`pong`, `ack`;
  - `reminder.due{nudge_id, deliveries, title, body, errand_id, preview, created_at, turn_text?}`, `reminder.settled{nudge_id}`.

  New suggestion frames are additive (`agent.suggestion`, `agent.action_updated`). Clients ignore unknown frames (§10).
- The deep link `/cabinet/leo?reminder=<id>` is redirected by the cabinet.

**Dropped:**

- `/v1/ai/agent/{chat,act,prewarm,reminder-context}` and `/v1/ws/voice`: web class. D1 records that the Swift kit's Leo module reaches users only through the unshipped iOS app.
- `/v1/proactive/feed*`: `unused`, FM-5.
- The old memory, personalization and proactive settings routes: replaced by `/v1/agent/*`.

### 13.3 Cabinet (Gorbusha)

The new design already has the Leo panel:

- contexts `personal` / `workspace` / `hub`;
- a step timeline;
- an "approval" badge;
- client-held history and an NDJSON mock.

This design turns that into a real client and adds what is missing. The frontend skills apply (composition, React performance, view transitions, interface guidelines).

| Surface | Change |
|---|---|
| Leo panel | threads from the server; scope = the panel context; a "Recent chats" menu (ADR 0068 AG-D2); streaming from SSE with resume; the step timeline keeps its ledger reducer (dedup by id, order by seq, terminal states final); answers with their sources and spaces; "Useful / Not useful" under each answer (AG-D13) |
| Action card | compound component (`ActionCard.Root/Header/Preview/Items/Actions`); shows the server preview, friction warning, taint note; approve/reject; per-item outcome; replaces the "needs approval" badge |
| Approvals inbox | new: pending actions across threads, errands and MCP |
| Leo feed ("Today") | new: suggestions, daily brief, feedback controls |
| In-context chips | owner features expose a slot; Leo fills it from `GET /v1/agent/suggestions?subject=` (composition over coupling) |
| Settings › Leo | the existing contract fields plus initiative level, quiet hours, channels, push devices, memory candidates |
| Memory page | list, edit, pin, forget, candidates, source of each fact |

**Engineering rules:**

- **Render cost.** A token re-renders only the live message. The run store (Zustand) is keyed by run, with selector subscriptions, and deltas are batched per animation frame. Markdown is incremental: finished blocks are memoised and only the tail block re-parses. That fixes W1. The renderer is the cabinet's own, on `marked`'s lexer; it never renders raw HTML, renders links only with `https`, `http`, `mailto` or a cabinet path, loads no remote resource, and is tested on unfinished Markdown and XSS (§17 Q-2, ADR 0068 AG-D6).
- **No hand-mirrored registries.** Types come from OpenAPI, and activity labels come from server activity codes plus i18n with a generic fallback. Cache invalidation follows `invalidates`, which every card carries once it has run — from `action.updated`, a decision's answer or a card re-read after a voice approval — once per card, so a decision outside a run's stream refreshes the screens too (fixes W2).
- **Lazy loading.** The panel, voice and Markdown extras load on first open, prefetched on hover or ⌘I (fixes W4).
- **Accessibility.** The panel is a dialog: focus moves in and out, Escape closes. The feed is `role="log"` and announces completed messages, not tokens. Mentions use combobox semantics (fixes W3).
- **Errors.** Errors are never written into the conversation (fixes W5). On logout, nothing of the thread stays in the browser beyond the HTTP cache.

---

## 14. Architecture decision records

| ADR | Decision | Replaces in the draft |
|---|---|---|
| [0023](../../adr/0023-leo-agent-core-layers.md) | Leo is one agent built as six separated layers across slices; LangGraph is infrastructure inside the agent slice; no multi-agent | one service package with tools reaching into every domain |
| [0024](../../adr/0024-leo-threads-in-the-home-database.md) | Threads and messages are authoritative in the home database; Valkey keeps only in-flight run state | client-held history + Redis checkpoint with 24 h TTL |
| [0025](../../adr/0025-leo-action-gateway.md) | Action Gateway: durable proposals, single-winner approval, frozen plans, idempotent execution, `outcome_unknown` instead of retries | interrupt in the checkpoint + 60 s Redis claim |
| [0026](../../adr/0026-leo-decision-layer-on-jev.md) | Decision Layer as a slice: versioned policies over Jev through the provider port, deterministic hard rules and fallbacks, records and calibration | constants, regexes and tariff filters scattered in code |
| [0027](../../adr/0027-leo-event-driven-proactivity.md) | Proactivity from outbox events, time-trigger rows and state transitions; value and moment judged per candidate; seen-based delivery; feedback | global 5-minute scans, static urgency, dead feedback |
| [0028](../../adr/0028-leo-skills-and-autonomy-levels.md) | Autonomy levels A0–A4 with no write before approval; skills as versioned packages that never grant rights | skills bound only to role prompts; implicit autonomy |
| [0029](../../adr/0029-leo-tools-owned-by-domain-slices.md) | Tools are `ToolSpec`s owned by domain slices, aggregated by composition; toolsets with routing | 130 tools in the agent package, all sent every round |
| [0030](../../adr/0030-leo-memory-v2.md) | Memory v2: admission by extraction + decision, supersession, provenance, untrusted rendering, switches on every path | regex capture of raw messages, longest-text merge |
| [0031](../../adr/0031-leo-context-budget-and-compaction.md) | Budgeted, cache-stable context with digests, `read_result` and background compaction | message-count cap, unbounded context files |
| [0032](../../adr/0032-leo-stream-protocol-v2.md) | `/v1/agent/*` with SSE events with ids and resume; native routes kept | `/v1/ai/agent/*` without resume; NDJSON mock |
| [0068](../../adr/0068-leo-agent-slice.md) | The agent slice's decisions: sources from tools, past conversations, a workspace's threads after membership ends, routes before studio, Leo in the admin panel, the cabinet's Markdown renderer, rules before Jev, eval gates, parts built with their consumer, skills, feedback and donated cases, LangGraph's boundary; turns on a dedicated `agent` queue's workers | sources on sample data; client-held history; no rating |
| [0069](../../adr/0069-decision-layer-slice.md) | The Decision Layer slice: Jev under Leo's cross-border consent while its endpoint stays zero-retention, a decision paid as background work with its cost row off the path, the first scope of routing, friction and injection, records without a person id and outcomes from the consumer, a human reference set beside the synthetic ones | the draft's scattered rules, unmeasured |
| [0103](../../adr/0103-leo-context-compaction-and-recovery.md) | Long-turn context compaction into a deterministic progress note with lossless `result_ref`s, in-place recent result digests, and retry of context-overflow refusals under progressive compaction | ending long turns `model_context_exceeded`; no in-turn context management |
| [0104](../../adr/0104-leo-no-artificial-work-limits.md) | No artificial call, repeated-read, failed-tool or round limits: the model pages and batches until the work is done, with context compaction, spend limits, per-call timeouts and segment hand-off as the real constraints | stopping a long store task at 10 reads, 8 calls a round or 100 rounds |
| [0117](../../adr/0117-leo-engine-knows-when-it-is-done.md) | A turn weighs what it has from the third round, progress is new data, a small memory is given whole, a silent model gives way after 12 s | a round ceiling; `tool_choice: none`; recall started at admission |
| [0118](../../adr/0118-leo-answers-trade-questions-in-one-query.md) | A company's turn always reads its own trade; one query with its schema card answers a trade question | loading toolsets round by round; a handbook tool |
| [0120](../../adr/0120-leo-changes-many-goods-by-one-rule.md) | A change over many goods is one rule the server resolves, freezes and applies once | the model writing every good itself; a plan tool; a subagent |
| [0121](../../adr/0121-leo-s-numbers-come-counted-and-dated.md) | A number comes counted by the server, with its scope and dates | sums made by the model; a second model that checks |
| [0122](../../adr/0122-leo-s-turn-survives-a-broken-answer-and-a-long-talk.md) | A broken round is asked again, a cut answer goes on by itself, a run outlives a short Valkey outage, a long conversation keeps its last exchange and its decisions | failing the turn; another model after a refusal; a stricter recall floor |

---

## 15. Implementation plan

Phases follow dependencies, not calendar dates. **P0** is needed for a usable Leo, **P1** for the target experience, **P2** follows. Each phase is a set of steps of the named Leo slice (or of the named slice) under the slice prompt in `docs/plan/prompts/S-feature-slice.md`. Each step ends with its gates, tests and evals.

| Phase | Priority | Content | Depends on | Exit criteria |
|---|---|---|---|---|
| 0. Decisions | P0 | Done 2026-10-08: this document, ADRs 0023–0033 and the amendments (§16) accepted. Left: OpenAPI for `/v1/agent/*`, SSE event schema (`agent` plan); `ToolSpec` contract (F6) | — | contract files committed |
| 1. Prerequisites | P0 | F6 provider port with `decide`, cost rows, spend reserve/settle, breaker per model; `identity`; F2 cabinet on Vite with MSW mocks of `/v1/agent/*` | F1 (done) | F6 and `identity` done |
| 2. Core | P0 | `agent` slice: threads, messages, runs; lease; run graph (model ⇄ reads); `PrincipalFactory`; context builder v1 (segments 1, 2, 4, 6–8); core toolset; SSE with resume; spans, metrics, `agent_runs`; eval harness with the trajectory and budget suites; model-facing registration. Cabinet: panel on the real API | 1 | turn works end to end on one slice's read tools (the first ready slice, e.g. `notes`); platform overhead measured ≤ 500 ms EU |
| 3. Action Gateway | P0 | `agent_actions`, plan/preview/execute contract, approvals, expiry, vault, outbox audit; action card and approvals inbox; property tests for inv-12 | 2 | invariant suite green; 0 double executions under fault injection |
| 4. Decision Layer | P0 (parallel to 3) | `decisions` slice: policies, Jev adapter, thresholds, fallbacks, records, shadow; synthetic 16-language sets; `turn.route` and `action.friction` in shadow, then active | 1; legal Q-3 before personal data reaches Jev | calibration gates pass; routing miss (`load_toolset`) ≤ 5% |
| 5. Memory v2 | P1 | `memory` slice: facts, admission, supersession, retrieval, profile core; compaction; memory page; the memory port for `notes` | 2, 4 | switches proven on every writer; safety suite green for memory |
| 6. Tool coverage | P0→P1 | Each domain slice ships its toolset in its own plan (§3.3); the agent provides the contract and evals | 2, 3 and the slice | trajectory suite per toolset |
| 7. Proactivity | P1 | `proactive` slice: signals from outbox, trigger rows, candidates, `proactive.value` and `proactive.moment`, suggestions, delivery via `/v1/ws/user` (native frames kept) and Web Push, seen-based arbitration, feedback; feed and chips; `daily_brief` and `meeting_prep` skills | 4, 5, 6; F6 scheduler | precision and dismissal measured; budgets and quiet hours proven by tests |
| 8. Errands | P1 | `errands` on the Action Gateway; re-validation; native reminder routes | 3, 7 | late or changed errands become proposals in tests |
| 9. Skills | P1 | Platform playbooks; SKILL.md import with install scan; routing by `turn.route` | 4, 6 | per-skill eval suites |
| 10. Voice and MCP | P1 | the agent port for `capture` with voice confirmation rules; the `mcp` registry projection with pending approvals | 3, 4 | A2 and A3 regressions covered by tests |
| 11. Hardening | P2 | Load test to the 100 K column; chaos (Valkey, Jev, provider, RU link); cost dashboards; calibration review cadence; standing approvals if the owner decides Q-4 | all | SLOs met under load |

**Critical path:** F6 → core → Action Gateway → tool coverage. The Decision Layer and the cabinet run in parallel. Proactivity is the largest P1 block and the most dependent one.

---

## 16. Proposed amendments to the target architecture

Accepted by the owner on 2026-10-08 and applied to [ARCHITECTURE.md](../ARCHITECTURE.md) in the same change.

| § | Today | Proposed |
|---|---|---|
| §8.1 "Leo state" | checkpoints in Redis, TTL 24 h; loss restarts the dialogue; writing action guarded by a one-time key | threads and messages in the home DB (authoritative); Valkey holds checkpoints of active and paused runs and run event logs only (≤ 24 h); writes guarded by `agent_actions` row state (ADR 0024, 0025) |
| §8.1 | — | new entities: `agent_actions`, `agent_suggestions` (+ deliveries, feedback), `proactive_triggers`, `memory_facts`, `agent_runs`, `agent_decisions` |
| §8.1 "Errand and schedule" | finished errands after 24 h | failed errands kept 30 days, visible to the user |
| §8.2 | partitioned tables list | add `agent_messages`, `agent_runs`, `agent_decisions` |
| §5 domains | `agent`, `errands` | add `decisions`, `memory`, `proactive` |
| §4.2, §18.2 AI providers | OpenRouter for chat, vision, embeddings, rerank, web search | add decisions: Jev (TypeSafe AI) through OpenRouter's Decisions API, pinned snapshot |
| §12 | errands rows run by the scheduler | add proactive time triggers as rows run by the scheduler the same way |
| §16.3 | Leo: platform overhead per turn | add: run platform failures < 1%; approved actions executed or failed with a code ≤ 30 s ≥ 99%; proactive precision tracked |
| §16.4 | monitors | add: action item executed twice; executed without approval; initiative delivered in quiet hours; memory written with memory off |
| §22 | legal review list | add TypeSafe AI (Jev) as a subprocessor: retention, DPA, cross-border consent coverage |

---

## 17. Open questions for the owner

| # | Question | Recommendation | Blocks |
|---|---|---|---|
| Q-1 | Where do memory vectors live: pgvector in the home DB or Qdrant? | **Decided 2026-10-08:** pgvector in the home DB for memory; Qdrant for knowledge and meetings ([ADR 0033](../../adr/0033-vectors-pgvector-for-memory-qdrant-for-knowledge-and-meetings.md)) | — |
| Q-2 | Streaming Markdown in the cabinet: `streamdown`, another library, or our own incremental renderer? (CLAUDE.md "Undecided") | **Decided 2026-10-23:** our own incremental renderer on `marked`'s lexer, with no raw HTML, allowed link schemes only and tests on unfinished Markdown and XSS; measured on a long answer in the agent plan's step 7 ([ADR 0068](../../adr/0068-leo-agent-slice.md) AG-D6) | — |
| Q-3 | Jev legal and contract: TypeSafe's retention and DPA are not published on the pages read; the endpoint is `alpha` | **Decided 2026-10-26 by the owner's rule** ([ADR 0069](../../adr/0069-decision-layer-slice.md)): Jev's published terms are no worse than those of Leo's models through OpenRouter — no training, its only endpoint zero-retention, the same transfer out of Russia — so Jev reads personal data under Leo's cross-border consent once a policy passes its gates and two weeks of shadow; it falls back to the rules when its endpoint leaves the zero-retention list. *As first written: until resolved, Jev runs only on synthetic data and in shadow over features without text* | — |
| Q-4 | Standing approvals (a confirmation given once for a class of writes)? | not now; revisit with acceptance data from phase 7, as an explicit amendment of inv-12 if ever | — |
| Q-5 | The agent's name after the rebrand: does "Leo" stay? | keep "Leo" in code and prompts (`agent` slice); the visible name is i18n | copy only |
| Q-6 | Voice approval of reversible actions by the server-verified transcript (§8.4) — acceptable, or screen-only for every write? | **Decided 2026-10-27 by the owner:** accept for reversible and compensable actions; screen for the rest ([ADR 0070](../../adr/0070-leo-voice-on-gemini-live.md), [LEO-voice](../../plan/packages/LEO-voice.md) step 8) | — |
| Q-7 | The brief named "Jev from TypeScript AI". The model found is **Jev by TypeSafe AI** (OpenRouter `typesafe/jev-1.13`); TypeScript appears only in its SDKs. Is that the intended product? | proceed with TypeSafe Jev | phase 4 |

---

## 18. Sources

- Jev: [OpenRouter — What is Jev](https://openrouter.ai/blog/insights/what-is-jev/), [How to use Jev](https://openrouter.ai/blog/tutorials/how-to-use-jev/), [Jev on OpenRouter](https://openrouter.ai/docs/guides/community/jev), [developersdigest — Jev guide](https://www.developersdigest.tech/blog/how-to-use-jev-typesafe-guide-2026). Latency and cost figures there are vendor or early measurements; this design budgets for them and requires our own measurement in phase 4.
- Agent patterns: the `agent-architecture` skill (21 agentic design patterns), used for the choices on routing, tool use, memory, human-in-the-loop, guardrails, evaluation, resource-aware optimisation and prioritisation.
- System design method: the `system-design-method` skill and its building blocks (requirements, estimates, trade-offs, failure modes).
