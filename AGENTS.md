# AGENTS.md — Gorbusha

Gorbusha.tech is a B2B electronics marketplace: four large suppliers ("the four whales") publish wholesale offers, and ~200 registered stores buy from them in one catalogue (monthly subscription 5 000 RUB per store). Supplier cabinet `/app`, store cabinet `/store`, operator panel `/admin` (Russian only), and Leo, an AI assistant working in the account's context.

**Design it as one trading space and lower the user's operational load.** Features share the account context and integrate through contracts, events or the HTTP API — never another slice's internals. A feature that demands attention without returning more of it does not belong here.

This file is the compact entry point. The full engineering rulebook is [`.claude/CLAUDE.md`](.claude/CLAUDE.md) — language, prompts, mandatory skills, checks, security and git workflow there remain binding, but some of its older product examples still describe the pre-Gorbusha platform. For current product architecture and status trust [`docs/gorbusha/`](docs/gorbusha/README.md) and the ADRs.

## Sources of truth

- **Product architecture:** [`docs/gorbusha/03-ARCHITECTURE.md`](docs/gorbusha/03-ARCHITECTURE.md) is normative for Gorbusha; [`docs/gorbusha/06-DECISIONS.md`](docs/gorbusha/06-DECISIONS.md); implemented/planned packages in [`docs/gorbusha/README.md`](docs/gorbusha/README.md) and `docs/gorbusha/07-*`–`21-*`. ADRs in `docs/adr/` record decisions. Where code and architecture disagree, say so and ask; do not choose silently. `docs/design/ARCHITECTURE.md` is the earlier platform architecture kept for infrastructure rules that were not superseded (async flows, storage topology, observability, §14 engineering rules); its product model is superseded by Gorbusha + ADR 0076–0080 and ADR 0094 (one EU database, one private S3 bucket, no data homes).
- **Full rulebook:** [`.claude/CLAUDE.md`](.claude/CLAUDE.md). Claude Code enforces its skills with `.claude/hooks/require_skills.py` (wired in `.claude/settings.json`); the same rules apply in OpenCode.
- **Backend reference:** [`backend/README.md`](backend/README.md) — boundaries, settings/production gate, error envelope, OpenAPI, transactions/RLS, migrations/partitions, Valkey/cache/S3, TaskIQ tasks, events/outbox, idempotency/pagination, roles and observability. Each slice has its own `README.md`.
- **Frontend:** [`frontend/AGENTS.md`](frontend/AGENTS.md), [`frontend/docs/architecture.md`](frontend/docs/architecture.md), [`frontend/docs/i18n.md`](frontend/docs/i18n.md), `frontend/src/i18n/GLOSSARY.md`. Use the `shadcn` skill for shadcn/ui work; inspect vendored components in `src/components/ui/` and `src/components/calendar/`.
- **Native compatibility:** [`contracts/README.md`](contracts/README.md) — frozen draft API/WebSocket baseline for shipped macOS/Windows 1.4.5 and external consumers (webhooks, OAuth redirects, MCP, Obsidian plugin, email/shared links).
- **Local environment:** [`docs/development.md`](docs/development.md) — authoritative setup, services, ports and test databases.
- **Leo / agents:** [`docs/design/leo/ARCHITECTURE.md`](docs/design/leo/ARCHITECTURE.md) and the `agent-architecture` skill.
- **Observability:** [`docs/observability.md`](docs/observability.md), [`deploy/observability/README.md`](deploy/observability/README.md).
- **Parity:** [`parity/README.md`](parity/README.md) — archived visual-baseline harness; it is **not a gate**.
- **Ignore stale templates:** [`frontend/CONTRIBUTING.md`](frontend/CONTRIBUTING.md) is an old Next.js/branch/PR template and conflicts with this repo. `docs/plan/STATUS.md` contains historical slice rows (read their notes); G-package status is in `docs/gorbusha/README.md`.

## Layout

- `backend/` — Python 3.14 + uv, async FastAPI modular monolith. One image, process roles `api`, `ws`, `workers --queue <critical|default|bulk|meeting|agent>`, `scheduler`, plus operator/migrate CLI commands. Package `backend/src/gorbusha/` has `core/`, `features/<slice>/`, `composition/`, `entrypoints/`, `migrations/`.
- `frontend/` — Vite SPA/PWA cabinet (`npm`): React 19.3 + React Compiler, TypeScript, React Router, TanStack Query, Zustand, `use-intl` (16 languages), Tailwind v4, shadcn `radix-nova`. Owns no API, business logic, database or queue; the backend is FastAPI only.
- `contracts/` — separate uv project: frozen baseline and compatibility harness; path dependency of backend dev deps.
- `parity/` — separate npm project: archived screenshot comparator (D2).
- `deploy/` — `local/` app stack + observability; `staging/` and `production/` Compose, release scripts and config; staging serves https://gorbusha.tech.
- `scripts/` — `local-env.sh`, `ci/check_repository.py`, `ci/check_secrets.py`, `load/`, `ops/`, `smoke/`.
- There is **no `site/` directory yet**; the Next.js public site is a `todo` package in `docs/plan/STATUS.md`.

## Environment and commands

### Local services

- Requires Docker 29.8+ / Compose 5.5+; frontend needs Node matching `frontend/.nvmrc` (currently 26.10.0) and npm 11; recording tests need `ffmpeg`/`ffprobe`.
- Root `.env` is gitignored: `cp -n .env.example .env` once. Compose works without it; the backend never reads `.env` itself — `uv` passes variables via `--env-file ../.env`. Section 2 = process settings (document every new setting there), section 3 = `TEST_*` values. `backend/.env` holds draft production values: treat as production and never point local tools/tests at it. `.env.production` is owner production secrets.
- `scripts/local-env.sh up|down|reset [--yes]|status` wraps `docker compose --file compose.dev.yaml --project-name gorbusha-local`. `reset` deletes only `gorbusha-local` volumes and asks first. Services listen on `127.0.0.1` only: PostgreSQL direct `15433` (migrator/admin/migrations), PgBouncer `16433` (app/tests), Valkey `16379`, LRU cache `16380`, Qdrant `16333/16334`, S3 `18333`, Mailpit SMTP `1025` / UI `8025`.
- Meetings work only: `docker compose -f compose.dev.yaml --profile meetings up -d --wait` (recording egress: add `--profile meetings-recording`; needs ~1.5 GB free RAM). Tests skip LiveKit unless `TEST_LIVEKIT_*` are set.
- **Never run `deploy/local/compose.app.yaml` roles alongside uv-run roles** — they share DB, Valkey and bucket (tasks/mail/sweeps collide). Stop that stack's scheduler and workers first. See `docs/development.md`.
- Mail is sent by a `critical` worker after the `scheduler` sweeps queued mail (every 2 s); both must run. Mail carrying codes/sign-in links requires `FERNET_KEY`. From `backend/`, `gorbusha email check --to … --locale ru` tests SMTP without DB/worker. Keep Docker hygiene: no aggressive `prune -a`; keep rollback images; confirm destructive actions per `docker-destructive-guardrails`.

### Backend (from `backend/`)

```bash
uv run --env-file ../.env gorbusha migrate upgrade    # once and after every new revision
uv run --env-file ../.env gorbusha api                # HTTP_PORT 8000, OPS_PORT 9100
HTTP_PORT=8001 OPS_PORT=9101 uv run --env-file ../.env gorbusha ws   # dev proxy expects 8001
uv run --env-file ../.env gorbusha workers --queue critical   # default|bulk|meeting|agent
uv run --env-file ../.env gorbusha scheduler
```

- Running several roles needs distinct `HTTP_PORT`/`OPS_PORT` (e.g. `HTTP_PORT=8001 OPS_PORT=9101`). Roles refuse to start when the schema is behind the code. Every role serves `/livez`, `/readyz`, `/metrics` on `OPS_PORT`; the API also serves `GET /v1/health`.
- Migrations: one Alembic history in `backend/src/gorbusha/migrations/`; create with `uv run alembic revision -m "…"`, apply through `gorbusha migrate` under `gorbusha_migrator` (session advisory lock, direct connection), never Alembic CLI upgrade. Changes are expand-only with a working downgrade (the test harness downgrades every run). New tables start closed to `gorbusha_app` until the migration grants them (`grant_to_application`); account-scoped tables need `enable_company_isolation`. Account tenancy is `account`/`account_id` in the API, while physical tables still use `organizations`/`org_id` (documented G0.2b bridge — do not blind-rename). Full rules in `backend/README.md`.
- Other operator commands: `gorbusha identity admin-password-hash`, `gorbusha files bucket-rules` (bucket lifecycle/CORS rules, needed for `dev:api` uploads and any new bucket), `gorbusha observability debug --user ID` or `--org ID --minutes N --reason …`. See `docs/development.md`.

### Frontend (from `frontend/`)

- `npm ci`; `npm run dev` (http://localhost:3000/app/ with MSW mocks); `npm run dev:api` proxies `/v1` to `BACKEND_URL` (default `http://localhost:8000`) and sockets to `BACKEND_WS_URL` (default `http://localhost:8001`). Admin opens at `/admin/dashboard`.
- Checks: `npm run typecheck` (generates message types then `tsc --noEmit`); `npm test` (Vitest: unit tests + architecture, i18n and OpenAPI-types-sync checks; focused run: `npx vitest run <file>`); `npm run build` (fails if mocks/source maps/CSP hashes/bundle budgets are wrong); `npm run check` / `check:fix` (Biome: 120 cols, double quotes, semicolons, sorted imports); `npm run i18n:check`; `npm run api:types`; `npm run i18n:rtl-smoke`.
- React rules: run independent data requests in parallel (no waterfalls); no barrel files or `export … from` re-exports — import defining modules by path; do not add `useMemo`/`useCallback` without measured need; hoist static values/heavy subtrees; prefer composition/`children` slots over boolean-flag components; load heavy modules dynamically. Navigate only through `@/lib/navigation`. Screens use semantic theme tokens (no arbitrary hex/rgb/hsl/oklch; named Tailwind palette colors only when a new color is truly needed) and should match neighboring screens' density, radius, spacing and responsive behavior.
- i18n: `/app` and `/store` text goes through `use-intl` catalogs in `src/i18n/messages/<language>/<namespace>.json` (16 languages; all keys/ICU must match English and follow the glossary). Admin `/admin` is Russian-only and its hardcoded text lives only in sources listed in `ADMIN_ONLY_SOURCES` (`src/scripts/i18n/localized-sources.ts`). Use `useFormatter()` for dates/numbers/units and the cabinet time zone — never `toLocaleString`, `"en-US"` or date-fns display formatters. Domain code stays free of `use-intl`. RTL: logical utilities (`ms-`, `me-`, `ps-`, `pe-`, `start-`, `end-`), mirror directional icons with `rtl:-scale-x-100`; inspect `frontend/docs/i18n.md` before adding text.

### Tests, generated files, CI

- Backend tests: `uv run --env-file ../.env pytest` (needs local services up; full suite takes ~47 min in CI). Focused: `uv run --env-file ../.env pytest tests/<path>/test_file.py -k name` or `tests/…::test_name`.
- **Tests read only `TEST_*` variables** (root `.env` section 3). The harness refuses non-loopback, non-test DBs or `TEST_*` URLs equal to runtime URLs; claims a free slot `gorbusha_test_<N>` via advisory lock, migrates to head, clears application tables via fixtures, downgrades to base, and fails if the catalog fingerprint changed. Never point tests at production; leave the slot clean (the harness does it automatically).
- After an HTTP-surface change: from `backend/`, `uv run --env-file ../.env pytest tests/composition/test_public_routes.py --update-openapi` rewrites `backend/openapi.json`; then `cd frontend && npm run api:types`; commit both (`npm test` fails if stale). `--update-routes` rewrites `backend/tests/composition/public_routes.json`; `uv run --env-file ../.env.example pytest tests/composition/test_observability_rules.py --update-rules` rewrites Prometheus rules and dashboards when objectives/monitors change.
- Contracts (from `contracts/`): `uv run pytest`, `uv run mypy`, `uv run ruff format --check . && uv run ruff check .`, `uv run python-doctor . --score`. If `draft/*.json` changed, run `uv run gorbusha-contracts render` and commit rendered `.md` too.
- Repo checks before commit: `python3 scripts/ci/check_repository.py` (tracked files only: file length limits and no tracked `.env*` except `.env.example`) and `python3 scripts/ci/check_secrets.py`.
- CI (`.github/workflows/ci.yml`) runs **by hand only**: `gh workflow run ci.yml --ref main`, intended after large batches; a green run on `main` triggers Release to staging. Jobs: repository rules, observability config, Semgrep, contracts, parity, backend (ruff, mypy strict, import-linter, `pytest --cov`, python-doctor 100, pip-audit), frontend (typecheck, test, build, react-doctor 100). A red CI on `main` is fixed before other work.

## Non-negotiable rules

Order of authority: user's current instruction > this file > a mandatory skill named here > other skills > habit. A skill's command is replaced by the repo command where they differ (e.g. use `npm run doctor`, never `npx react-doctor@latest`).

### Language and model-facing text

- Instructions, docstrings and everything a model reads are **English**; code comments (including TS) are **Russian**; log messages are Russian with English field/event keys; user-facing text (UI, email, HTTP errors) goes through i18n in the user's language (admin panel: Russian).
- Model-facing text is wider than prompts: system instructions, tool `name`/`description`, parameter descriptions and `enum` values, **tool return labels/statuses/hints**, errors returned to models, server thread markers, MCP instructions, auxiliary prompts. Register every new model-facing source in `backend/tests/model_facing/registry.py` in the same commit; tests assert English. Language names in their own script and translated keyword-list entries are legitimate values, not instructions.
- No branching logic depends on language: keyword lists, word regexes and "yes"/"no" checks must cover all 16 languages or not exist.
- Never write English comments just because the instructions are English (tests check every Python docstring is English).

### Architecture, production and files

- **Feature-first vertical slices only.** Backend layout per slice: `contracts/`, `domain/`, `application/`, `infrastructure/`, `channels/`, `module.py`, `README.md`. Import-linter enforces: `entrypoints -> composition -> features -> core`; slices import other slices only through their `contracts` module/package; `core.kernel` and slice `domain/` are framework/driver/transport/AI-SDK free; provider SDKs only in `core.ai`; LangGraph only in `features/agent/infrastructure/turn_graph.py` and `turn_saver.py`; `core.agent_tools`, `core.ports`, `core.account_data` are light value contracts. Run `uv run lint-imports` after changing imports.
- Frontend slices live in `frontend/src/features/<slice>/` with `domain/`, `data/`, `api/`, `model/`, `ui/`, `mocks/` layers; `src/app/` is routing/pages only; shared code (`components/`, `hooks/`, `lib/`) is business-agnostic and never imports `features/` or `app/`; page modules stay small (`PageMeta`, query parsing, slice screen). `src/scripts/architecture.test.ts` enforces boundaries and no-barrel/acyclic rules.
- **File limits:** hand-written source ≤ **300 lines** in `backend/`, ≤ **200 lines** in `frontend/` (also `site/`; parity TS 200 / Python 300), counting every line. Split by responsibility before reaching the limit. Exempt: files under `generated/` or `__generated__/`, Alembic migrations (`migrations/versions/`, `alembic/versions/`), files with `@generated` in the first five lines. There is no register of exceptions ([ADR 0119](docs/adr/0119-dependency-direction-is-enforced-everywhere.md)).
- **Suppressed rules:** `noqa`, `type: ignore`, `nosec`, `biome-ignore`, `react-doctor-disable` state their reason in the same comment or on the line above; `scripts/ci/check_repository.py` rejects one that does not.
- **Production by default:** no temporary solutions, `TODO` instead of implementation, "fix later", demo/MVP shortcuts, debt without a stated reason, look-only changes or technology swaps without objective gain. New behaviour ships with tests; significant architectural changes update docs and an ADR in the same task. Performance is design-time: audit bottlenecks while building, measure before/after for performance changes, and keep design point 10 000 DAU / verified to 100 000 DAU in mind. Backend async-first (no blocking I/O in the event loop); frontend targets LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1.
- Dependencies: stable versions only; pinned in lock files/images; before adding a library check existing deps first; before major/minor upgrades read changelog, check breakage and run full tests — never "upgrade to latest" blindly.

### API, data, errors, config, observability

- REST APIs with predictable URLs, strict typing, correct statuses, pagination for large collections, full OpenAPI. Slices raise `AppError(code, HTTPStatus.…, params=…, detail=…)` from `core.kernel.errors` and never build error bodies; the snake_case code is the client i18n key `errors:<code>`. Native routes keep the draft contract — see `contracts/README.md` for error `detail` shapes, date formats, case-insensitive UUIDs, desktop sign-in/CAPTCHA, WebSocket auth (no token in query) and the accept-then-1013 close rule; never assume a `web` route may break a `native` or `external` one.
- **Store market must never expose supplier purchase price or markup**, only sale price, stock, SKU and supplier profile. Account isolation is enforced by PostgreSQL row-level security for `gorbusha_app`; superusers/owners bypass it silently, so tests use the app role through PgBouncer and new account-scoped tables must get RLS in the migration.
- Database: one EU PostgreSQL via psycopg 3 behind PgBouncer transaction mode — no server-side prepared statements, no session state, no `SET` outside `SET LOCAL`, no session advisory locks or `LISTEN`. Slices use injected `Transactions.begin(TenancyScope(...))`: short transactions, commit before responding, **never hold a DB transaction across an external call**. Constraints and integrity live in PostgreSQL; one Alembic history; expand-only migrations with working downgrade; model/schema comparison test must stay clean.
- Caching/queues/storage: Valkey (task streams, locks, rate limits, ephemeral state) and the LRU cache are separate containers — never mix eviction with task storage. Clients are injected from `composition`, never globals; keys use `gorbusha:<purpose>:…`; one bucket with presigned uploads/downloads. Tasks retry only where declared and must tolerate running twice; events go through the transactional outbox with restricted value-only fields (no emails/names/titles).
- Configuration: environment variables only via `pydantic-settings`; no `.env` reading in code, no secrets in source/git, every new variable documented with purpose in `.env.example` section 2 (a test keeps settings and example in sync). The production gate (`ENVIRONMENT=staging|production`) refuses unsafe settings; never weaken it.
- Errors/logging: handle every error explicitly (no bare `except`, no swallowed exceptions); `print()` never replaces logging. New features are observable: `structlog` JSON lines (Russian message, English keyword fields, context ids), metrics through the injected registry with bounded labels, traces/OpenTelemetry where applicable. Never log passwords, API keys, JWTs, tokens, request bodies/headers/query strings, personal data or secrets; redaction and privacy canaries are tested.
- Naming is clear and business-meaningful: never `utils2`, `helpers_new`, `service_final`, `temp`, `test123`, `data2`, `new_service`.

### Mandatory skills

Load each zone's skill **before** designing for it or writing in it; apply it before finishing; **report every loaded skill in the final message and any recommendation you skipped with the reason**. A skill that cannot load is a blocker for that zone.

| Zone / trigger | Required skill(s) |
|---|---|
| Backend (`backend/`) | `fastapi` (primary engineering standard; wins over habit) |
| Frontend (`frontend/`, `site/`) | `vercel-react-best-practices`, `vercel-composition-patterns`, `vercel-react-view-transitions`, `web-design-guidelines` |
| shadcn/ui components, styling, registries, `components.json` | `shadcn` (from `frontend/AGENTS.md`; `npx skills add shadcn/ui` if absent) |
| Docker / Compose edits or state-changing Docker commands | `docker-project-foundations`, `docker-build-strategies`, `docker-compose-patterns`, `docker-destructive-guardrails` |
| Python code health (`python-doctor`, `mypy` in backend) | `python-doctor` |
| React code health (`npm run doctor` in frontend) | `react-doctor` |
| Leo tools/agent/memory/proactivity/approvals | `agent-architecture` + `docs/design/leo/ARCHITECTURE.md` |
| Public pages, SEO, AI search visibility | `docs/seo/STRATEGY.md` + mapped `seo-*` skills |
| Architecture, data model, interfaces, async flows | `docs/gorbusha/03-ARCHITECTURE.md` + ADRs (documents, not skills) |

The hook blocks edits in `backend/`, `frontend/` and Docker files, state-changing commands in those zones, state-changing `docker`, and the quality gates until required skills are loaded; tests are in `.claude/hooks/test_require_skills.py`. `docker-agent-*` / `docker-sandboxes-*` apply only if Docker Agent or Docker Sandboxes are actually used.

### Checks and gates

Order: (1) after each stage — builds/starts, no import errors, types intact, no regressions, fits architecture; (2) before declaring finished — all tests pass, migrations correct, test DB clean, self-review (philosophy, architecture, performance, security, readability, typing, errors, duplication, feature-first, compliance + loaded skills); (3) once after the task is complete — code-health gates by changed zone (do not re-run lower levels at higher ones):

| Changed files | Gate (from zone directory) | Pass condition |
|---|---|---|
| Only `backend/` | `uv run python-doctor . --score`; `uv run mypy .` | prints `100`; strict, no errors |
| Only `frontend/` | `npm run doctor -- --score` | prints `100` |
| Both | backend gate, then frontend gate | |
| Neither | none | |

Use the pinned doctor versions from `pyproject.toml`/`package.json`; never an unpinned `npx …@latest`. Also run relevant `ruff format --check`/`ruff check`, `lint-imports`, `npm run typecheck`, `npm test`, `npm run build` for the zones you touched. Fix code rather than silencing rules; if a gate cannot pass, list remaining findings and why instead of claiming 100.

### Git workflow, security, ownership

- Development is linear **only on `main`**. Never create a branch or git worktree.
- **Commit only after the user explicitly says «Принято».** No commits without that approval. One logically complete task = one atomic commit; do not combine unrelated changes.
- Commit only your own paths, listed explicitly: `git add .`, `git add -A` and `git commit -a` are forbidden because parallel sessions share the working tree. Do not touch or discard another session's files.
- A commit is done only after `git push origin main`; local `main` must equal `origin/main` when the task ends. Push immediately. `--force` / `--force-with-lease` on `main` are forbidden. If push is rejected: `git pull --rebase origin main` then push; never merge.
- Security is a requirement of every feature: secrets live only in environment variables; never hardcode them, commit `.env*` (except `.env.example`), log secrets/tokens/PII, or disable a security check for convenience. Never read, print or decrypt `.env.production`, `backend/.env` or any secrets directory. Do not choose another data provider or work around a missing managed resource without asking the owner (one EU PostgreSQL, one private S3 bucket — Timeweb `ru-1` until the owner moves it — and Valkey; no data homes).
