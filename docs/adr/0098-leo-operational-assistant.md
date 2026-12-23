# ADR 0098 — Leo works for each side of the market and makes reversible changes itself

- **Status:** decided by the owner on 2026-12-14. The owner's brief of that day asks for Leo as
  the operational assistant of each role — administrator, supplier, store — with the deepest access
  the role allows and real actions, not imitations. Two choices were put to the owner the same
  day: **reversible changes run without confirmation, irreversible ones wait for it** (LO-D1), and
  **the administrator's Leo acts only through the admin panel's operations** (LO-D6). LO-D1 amends
  inv-12 of the [target architecture](../design/ARCHITECTURE.md) §9; LO-D6 amends
  [ADR 0068](0068-leo-agent-slice.md) AG-D5.
- **Package:** [LEO-operations](../plan/packages/LEO-operations.md) — package 1 (LO-D1–LO-D5) is
  built with this ADR; packages 2–5 followed it, package 5 (LO-D6) on 2026-12-15.
- **Context documents:** [Leo architecture](../design/leo/ARCHITECTURE.md) §6.3, §7.3–§7.4, §8.1–§8.4,
  §9.2; [ADR 0025](0025-leo-action-gateway.md), [ADR 0028](0028-leo-skills-and-autonomy-levels.md),
  [ADR 0029](0029-leo-tools-owned-by-domain-slices.md), [ADR 0068](0068-leo-agent-slice.md),
  [ADR 0076](0076-gorbusha-accounts-and-portal-roles.md), [ADR 0097](0097-identical-products-by-every-characteristic.md).

## Context

Leo had tools over most of the cabinet, but it did not act as the person's right hand:

- every write, however small, stopped the run on a card, and the policy asked for one change at
  a time, so a task of several steps took as many clicks;
- Leo did not know whom it worked for: the company, its side of the market and the person's job
  there were visible only to single tools;
- mail and messenger reads returned another company's words without an untrusted label, so they
  neither raised the run's taint nor reached the injection suites;
- the catalogue's SQL tool was declared a read but ran `INSERT`, `UPDATE`, `DELETE` and
  `TRUNCATE` with no card, no count and no idempotency key — a write outside the gateway;
- a supplier could not move an incoming order through its statuses with Leo;
- the administrator's Leo read platform aggregates only (AG-D5).

## Decision

1. **LO-D1 — reversible changes run at once.** A write whose spec is `reversible` runs without a
   card when all of these hold: it comes from Leo's own turn (text or voice), the person's switch
   Settings › Leo › «Изменения без подтверждения» (`agent_settings.autonomy`, on by default) is on,
   and its card would ask for no care — the run read no text from outside Gorbusha and no friction
   judge asked for a warning (`domain/autonomy.py`). The gateway's one path stays: the action is
   stored `approved` with `approved_via = 'auto'` and audited (`proposed`, then `approved` via
   `auto`), claimed once, its item marked `executing` before its slice applies it under
   `action:index`, then ended — in the run (`application/auto_actions.py`). The run does not
   pause: the model reads the slice's own answer (`DONE`), a refusal (`NOT_DONE`) or an unknown
   outcome (`UNKNOWN`), and the cabinet receives the card already settled, marked «Сделано Leo»,
   with the data it changed. Compensable and irreversible writes — an order sent, a letter, a
   message, a deletion — and every write of a tainted run wait for the card as before; one card
   waits at a time, and changes Leo may make run in the model's order beside it. A slice's
   proposal port, errands, external MCP clients and background runs never get LO-D1. inv-12 now
   reads: a writing action runs at most once, and only after confirmation unless it is reversible
   and the person allows such changes in a clean run.
2. **LO-D2 — another company's words are untrusted.** `mail.search` and `mail.read` carry the
   `mail` label; `messages.conversations` and `messages.history` carry the new label
   `message:foreign` of Leo §7.4's closed set. Both channels join the injection corpus and the
   `content.injection` dataset. Because a tainted run never makes a change itself (LO-D1), text a
   counterpart wrote cannot steer a change without the person's card. Every messenger write needs a
   card: a sent message and an edit the other side has seen are compensable, a deletion is
   irreversible.
3. **LO-D3 — Leo knows whom it works for.** Segment 4 names the thread's company, its side of the
   market (a supplier or a store, in English words) and the person's job there. The policy
   (`leo-policy@2026-12-14`) asks Leo to act for the person and their company, to carry a task
   through to its result in the turn, to put a task's items into one call when a tool takes
   several, and to take prices, stock, totals and margins only from the numbers tools return. For
   a store an offer is the same product only when model, memory, colour and country match
   (ADR 0097); before buying Leo compares every supplier's offer of it and says why the chosen one
   is the cheapest available. The descriptions of reversible tools no longer promise a card.
4. **LO-D4 — catalogue SQL behind a card.** Amended by
   [ADR 0116](0116-sql-console-closed-function-list.md): only listed functions, an answer of at most 4 MB.
   Leo's `catalog.query`, `catalog.schema` and the page's
   editor only read, by the account's side: a supplier its catalogue tables, a store its market's
   views and the public supplier directory. A change of rows goes through the new
   `catalog.change_rows`: its plan rehearses the statement in a savepoint rolled back at once, under
   row-level security, and freezes it with the rows it changes; the card shows the statement and
   the count and is irreversible; on approval the statement runs once under its key and must
   change exactly that many rows, or the change is a conflict and rolls back; the account's market
   listings are rebuilt after it. The SQL tools form the toolset `catalog_sql`, which the products
   page brings beside `catalog` (a toolset holds at most eight tools). The person's own console
   is unchanged.
5. **LO-D5 — both sides move orders.** `orders.status` plans a move for a supplier as for a store,
   within the side's transitions (`SUPPLIER_NEXT`, `STORE_NEXT`); it is compensable, since the
   other side sees the move, so it always waits for a card.
6. **LO-D6 — the administrator's Leo (amends AG-D5).** It reads every supplier's and store's data,
   their correspondence with each other and their conversations with Leo; each read of a person's
   content is written to the operator's audit. It acts only through the admin panel's own
   operations — blocking and returning accounts and people, support replies, complaints and
   sanctions, plans and promo codes — each on a card; it never changes anything inside a company's
   cabinet. Built in package 5 (2026-12-15): an operator tool's spec is marked `operator` — offered
   to the operator alone, never on MCP, its write never reversible — and its handler refuses any
   other caller; the reads of conversations write `conversation_read`, `leo_threads_listed` and
   `leo_thread_read` to the admin's audit log; the operator's cards are decided under
   `/v1/admin/agent/actions`.
7. **LO-D7 — the order of the rest.** Package 2: the store's purchasing — identical offers of every
   supplier, an exact plan of the cheapest combination under stock and each supplier's minimum
   order, and the purchase placed on one card with every line, price and total, re-checked at
   execution. Package 3: the supplier's product edits in batches, a store's history with the
   supplier, a message to a store that has no conversation yet. Package 4: the store's own products
   and markups. Package 5: LO-D6.

## Alternatives considered

- **Keep a card on every write, one card per task.** Kept inv-12 literally, but a task of several
  reversible steps still needs the person at each one; the owner chose LO-D1.
- **Standing approvals per class of writes** (Leo §17 Q-4). More configuration for the person and
  no gain over a reversibility rule the specs already declare.
- **Let the administrator's Leo act inside a company's cabinet.** Rejected by the owner: an operator
  writing into a company's data with an assistant's hands is not an operation the panel offers.

## Consequences

- Reversible changes take effect without a click; every one stays in the audit (`via = auto`), on
  its settled card in the conversation and under the person's switch. Their outcomes keep L-N5's
  monitors: an item executed twice or without an approval still pages.
- A reversible write whose slice changes data another company sees immediately must be declared
  compensable, or it would run without a card; `orders.status` and `messages.edit` were
  re-declared for that reason. A new write tool's reversibility is reviewed with this in mind.
- Runs that read a counterpart's mail or messages ask for a card on every change and show what the
  change was prepared from.
- Leo can no longer change catalogue rows by SQL without the person seeing the statement and the
  count; the console's own SQL is unchanged.
