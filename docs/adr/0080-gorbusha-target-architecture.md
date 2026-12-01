# ADR 0080 — Gorbusha target architecture derived from the frontend

- **Status:** proposed; needs the owner's confirmation (the whole target plan). It records the method and the
  retained/excluded boundary; individual decisions are ADR 0076–0079 and
  [06-DECISIONS.md](../gorbusha/06-DECISIONS.md).
- **Packages:** all backend slices and the frontend adaptation packages.
- **Context documents:** [functional map](../gorbusha/01-FUNCTIONAL_MAP.md); [Gorbusha reconciliation](../gorbusha/02-SHOSAI_RECONCILIATION.md); [target architecture](../gorbusha/03-ARCHITECTURE.md); [API contracts](../gorbusha/04-API_CONTRACTS.md); [backend plan](../gorbusha/05-BACKEND_PLAN.md); [Gorbusha architecture](../design/ARCHITECTURE.md); [Gorbusha slice map](../plan/SLICE_MAP.md).

## Context

Gorbusha is a B2B electronics marketplace built on the frontend of Gorbusha. The frontend was reworked: the
supplier cabinet (`/app`), the store cabinet (`/store`) and the operator panel (`/admin`) now cover price-list
import, a unified catalogue, markup, a market, purchase drafts and orders, sales, messaging, API access,
dashboards, teams, support and a reduced collaboration surface (mail, meetings, calendar, kanban, files, Leo).

The Gorbusha backend is a modular monolith with a strong reusable infrastructure and a different product model
(person + workspaces + per-resource sharing; meetings/notes/knowledge/hubs/Leo initiative). Copying it would
carry features with no Gorbusha screen. Rewriting it would lose battle-tested infrastructure. The task was to
audit the frontend, reconcile it with Gorbusha, and form a target plan that keeps the right infrastructure and
drops the rest.

## Decision

1. **The frontend is the functional source of truth.** A backend feature exists only if a routed Gorbusha
   screen, a confirmed user scenario or an external contract needs it.
2. **Keep the Gorbusha infrastructure, not its product behaviour.** `core/` (settings, home-aware DB, Valkey,
   cache, S3, outbox, TaskIQ, idempotency, pagination, error envelope, access policy, RLS, observability,
   e-mail, crypto, agent tools) is retained. The product slices are rebuilt or adapted.
3. **Architecture rules are unchanged:** one modular monolith; `core/`, `features/<slice>/`, `composition/`,
   `entrypoints/`; feature-first vertical slices; Clean Architecture inside a slice; explicit `contracts`
   between slices; import-linter; no framework in the domain; production by default; tests with the code;
   Python Doctor 100, React Doctor 100, mypy strict, Ruff, Bandit, Semgrep, pip-audit.
4. **Target slices:**
   - reused/adapted: `identity`, `accounts` (from `workspaces`), `files`, `tasks`, `meetings`, `notes`,
     `billing`, `agent`, `studio` (models only), `alerting`, `connectors` (infrastructure);
   - new: `catalog`, `orders`, `sales`, `messaging`, `api_access`, `analytics`, `calendar`, `mail`, `support`.
5. **Excluded:** Gorbusha workspaces/projects/teams/shares, hubs, commitments, knowledge, proactive, errands,
   MCP, team chats, releases/download, telemetry, memory UI, decisions product surface, desktop capture/voice,
   public site, leads.
6. **Tenancy is account-based** (ADR 0076); the catalogue separates supplier cost from store sale price
   (ADR 0077); orders have one store, one lifecycle and reservations (ADR 0078); API access is a scoped public
   platform (ADR 0079).
7. **The target data homes are kept** (RU/EU, home-aware core, EU compute plane), with a decision to confirm
   (GB-D12).
8. **The implementation is phased**: G0 foundation/accounts, G1 catalog, G2 orders, G3 sales, G4 messaging,
   G5 API access, G6 analytics, G7 support, G8 retained collaboration, G9 frontend adaptation, G10 hardening.
9. **The repository docs are updated in the same change:** `.claude/CLAUDE.md` product sections, the docs
   index, the slice READMEs, and an ADR for every significant decision.

## Consequences

- A smaller, coherent backend: the marketplace loop is the core; collaboration is a retained support surface;
  Gorbusha's unused features are not maintained.
- A large but well-ordered migration: G0 renames and changes tenancy; later packages add vertical slices.
- The frontend must move off mocks and accept the contract changes (canonical statuses, sale price, no client
  price, account settings) — G9.
- The existing Gorbusha docs remain as infrastructure references but are no longer the product specification;
  the Gorbusha docs become the plan of record.
- The quality gates and the mandatory skills stay the same.

## Alternatives Considered

- **Copy the Gorbusha backend and add Gorbusha screens.** Carries workspaces/knowledge/hubs/proactive and a
  contradictory product model; large dead surface.
- **Rewrite from scratch.** Loses the home-aware core, outbox, TaskIQ, idempotency, observability, tests and
  operational lessons; unacceptable risk.
- **Keep Gorbusha as the product and bolt Gorbusha on.** Two products in one codebase; no coherent tenancy.
- **Implement only the marketplace and drop collaboration/Leo.** Contradicts the routed frontend (meetings,
  mail, calendar, kanban, files, Leo) and removes a differentiator.

## Revisit When

- The owner confirms Gorbusha is Russia-only → collapse to one home while keeping the mechanism (GB-D12).
- Public onboarding/self-service is approved → add registration, plan purchase and moderation (GB-D9).
- A collaboration feature grows beyond support (e.g. real team chat) → a new slice with its own decision, not a
  resurrection of Gorbusha's product surface.
