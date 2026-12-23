# Gorbusha — Target Architecture

- **Status:** target state, fixed by the owner on 2026-09-30; web applications amended on 2026-10-07 ([ADR 0021](../adr/0021-public-site-on-nextjs-cabinet-on-vite.md)); Leo amended on 2026-10-08 ([Leo architecture](leo/ARCHITECTURE.md), ADR 0023–0033); domains and workspaces amended on 2026-10-13 by the slice map ([ADR 0038](../adr/0038-feature-slices-derived-from-the-product.md), [ADR 0039](../adr/0039-one-account-per-person-with-workspaces.md)); identity amended on 2026-10-14 ([ADR 0045](../adr/0045-identity-sessions-registration-and-deletion.md), [ADR 0046](../adr/0046-platform-languages-follow-the-cabinet.md)) and on 2026-12-11 ([ADR 0095](../adr/0095-accounts-opened-by-the-admin.md): no self-service registration, Turnstile on every sign-in); workspaces amended on 2026-10-17 ([ADR 0053](../adr/0053-workspaces-access-rls-invitations-and-deletion.md)); billing amended on 2026-10-17 ([ADR 0054](../adr/0054-billing-plans-payments-trials-and-refunds.md)); meetings amended on 2026-10-19 ([notes plan](../plan/slices/notes.md) MT-D1, MT-D2, MT-D5 and the transcript's partition key; recorded in ADR 0056 by the plan's step 1); Leo's Decision Layer amended on 2026-10-26 ([ADR 0069](../adr/0069-decision-layer-slice.md): Jev under Leo's cross-border consent, decision records and outcomes). Normative: where this document and an implementation disagree, the implementation is wrong or this document is updated first.
- **Diagram:** [architecture.html](architecture.html).
- **Scope:** B2C and B2B (small and mid-size companies, 5–200 seats) on one platform.
- **Placement:** one compute plane in the EU; one PostgreSQL database in the EU and one private S3 bucket ([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)).

---

## 1. Product scope

| id | Capability | Priority |
|---|---|---|
| fr-1 | Live meeting: audio capture, real-time transcription, in-meeting hints and answers | core |
| fr-2 | Post-meeting analysis: notes, decisions, tasks, map — also when the client never signalled the end | core |
| fr-3 | Workspace: meetings, notes, knowledge base, search, tracker, calendar, files | core |
| fr-4 | Leo: AI agent with tools; writing actions require confirmation | core |
| fr-5 | Payments: a store pays the platform's owner in cash and the admin opens its account ([ADR 0123](../adr/0123-stores-pay-in-cash-and-access-follows-the-account.md)). Card payments — auto-renewal, acquirers, reconciliation, as the sections below describe them — hold from the day an acquirer is connected | core |
| fr-6 | Sign-in and sessions: a password the admin hands over, devices ([ADR 0095](../adr/0095-accounts-opened-by-the-admin.md)) | core |
| fr-7 | Residency: all data in one database and one bucket in the EU ([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)) | core |
| fr-8 | Export and full deletion of account data, including revocation of external grants | core |
| fr-9 | Voice assistant and simultaneous call translation | core |
| fr-10 | Video rooms and recordings (LiveKit), broadcasts, room whiteboard | core |
| fr-11 | Public site (landing, pricing, documentation, help centre, blog) and public pages of shared links, in 16 languages; server-rendered ([ADR 0021](../adr/0021-public-site-on-nextjs-cabinet-on-vite.md)) | stretch |
| fr-12 | Workspace (a company's shared space): creation, invitations by link and email, joining by verified email domain; roles owner, admin, member, guest; teams | core |
| fr-13 | Access inside a workspace: meeting, note, folder, file and knowledge item visible to the owner, selected members or teams, or the whole workspace; search and Leo see only what the user may see | core |
| fr-14 | Workspace administration: seats, members and roles, default access level, meeting retention, audit log, export and deletion of company data | core |
| fr-15 | Company billing per seat, monthly or yearly: invoice and closing documents for Russian legal entities; card or invoice for foreign companies | core |
| fr-16 | Server-side transcription of Gorbusha video rooms per participant track; the speaker is known without diarization | core |
| fr-17 | Enterprise sign-in (SAML, OIDC) and SCIM provisioning | next step |

## 2. Non-functional targets

| id | Axis | Target |
|---|---|---|
| nfr-1 | Availability | 99.9% per month for sign-in, meeting capture and payment. Third-party AI outages are excluded and must degrade, not stop capture |
| nfr-2 | RPO | ≤ 5 min on database node loss; no acknowledged payment is lost on ordinary failover |
| nfr-3 | RTO | ≤ 1 h on server or database node loss; ≤ 4 h for data corruption or operator error (restore from backup) |
| nfr-4 | Residency | Primary data lives in the one EU database and the one bucket. Derived copies (Valkey state, task payloads, vector points) stay in the EU plane with the retention of §6 | — |
| nfr-5 | Scale | 10 000 DAU, of which 3 000 company seats = 2 600 concurrent meetings; verified by calculation up to 100 000 DAU |
| nfr-6 | Live latency | Transcript line on screen p95 ≤ 2 s after the end of the phrase; platform share ≤ 300 ms |
| nfr-7 | API latency | Cabinet reads p95 ≤ 300 ms; platform overhead of a Leo turn ≤ 500 ms | — |
| nfr-8 | Post-meeting | Notes ready p95 ≤ 10 min after the meeting ends |
| nfr-9 | Capture durability | A transcript line shown to the user survives process death |
| nfr-10 | Money | Zero double charges; the acquirer is acknowledged only after commit |
| nfr-11 | Cost and operations | ≤ 100 000 ₽/month infrastructure at the design point; one operator; Docker Compose and managed services |
| nfr-12 | Migration | Maintenance window ≤ 30 min at night; shipped desktop and mobile clients keep working without an update |
| nfr-13 | Deletion | Account deletion removes data from every store and revokes external grants |
| nfr-14 | Cross-border | Audio and text reach foreign AI providers only with consent (user, or company as data operator); a transit node stores nothing | — |
| nfr-15 | Company isolation | No API response, search result or Leo answer contains data of another company or a resource the user has no access to |
| nfr-16 | Member removal | A removed member loses the workspace at the next request; their sessions and Personal stay ([ADR 0039](../adr/0039-one-account-per-person-with-workspaces.md)); content they created stays with the company |
| nfr-17 | Audit | Every administrative action and access change is recorded; retention 12 months |
| nfr-18 | Company onboarding | Company creation, invitations and card payment are self-service; invoice payment is confirmed by the next business day |

## 3. Design point

| Quantity | Value | Derivation |
|---|---|---|
| Users | 10 000 DAU: 7 000 B2C, 3 000 company seats (~100 companies × 30) | owner |
| Database | one PostgreSQL database in the EU, reached over the private network | ADR 0094 |
| Recording | B2C 60 min/day, company seat 120 min/day → 780 000 min/day, 19 500 meetings/day | assumption |
| Concurrent meetings | 2 600 peak | 780 000 ÷ 600-min window × 2 peak |
| WebSockets | ≈ 8 700 peak | 2 600 × 2.2 + 3 000 open cabinets |
| WS processes | 11 under load, 13 with reserve | 250 meetings per process (to be measured) |
| Audio | 2.0 Gbit/s in, 2.66 Gbit/s to providers; 99 TB in / 132 TB out per month | PCM16 24 kHz × 2 channels; base64 × 4/3 |
| Transcript writes | 289 lines/s peak | 400 lines per meeting-hour |
| Transcript storage | 5.2 M rows/day; ≈ 1.9 TB/year | ≈ 1 KB per row with indexes |
| Meeting vectors | 0.78 M windows/day; 437 GB/year | one window per minute, 512-dim halfvec |
| Post-meeting runs | 5 850 in the peak hour; 292 in flight | 30% of meetings end in the peak hour; 180 s per run |
| HTTP | 2.0 M/day; 116/s peak | 200 requests per user per day, peak × 5 |
| DB time per request | ≈ 4 ms (4 round trips over the private network) | round trip plane → DB < 1 ms |
| Held DB connections | ≈ 1 for cabinet reads; ≈ 1 for transcript batches | 116/s × 4 ms; 13 × 2 batches/s × 3 × 1 ms |
| Events | ≈ 6–7/s peak | ≈ 4 events per meeting |
| Audit log | ≈ 20 000 events and 20 MB/day; 7 GB/year | 100 companies × 200 actions |
| Speech-to-text cost | $2 340–4 680/day; per company seat $7.92–15.84/month | $0.003 per audio minute, 1–2 channels |
| Restore time | 300 GB ≈ 0.8 h; 1 TB ≈ 2.8 h | 100 MB/s |
| Availability | plane availability × database availability | e.g. 0.999 × 0.9995 = 99.85% |

## 4. Topology

### 4.1 Placement rules

1. All application processes run as **one deployment in the EU** (the compute plane), next to the AI providers and the database.
2. Data lives in **one PostgreSQL database in the EU**, on its own machine reached over the private network, behind PgBouncer on the plane, and in **one private S3 bucket** ([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)). There are no data homes: no request, token or task chooses a database.
3. A request opens its database session in that database; tenancy is enforced inside it by row-level security (§7).

### 4.2 Components

| Component | Where | Responsibility | Scaling |
|---|---|---|---|
| Clients | user devices | Web cabinet (Vite SPA, PWA); public site in the browser; macOS, iOS, Linux, Windows apps; external MCP clients. One base URL `gorbusha.tech` ([ADR 0040](../adr/0040-shosai-tech-is-the-domain.md)); the shipped native clients call `whisperer.one`, pointed at v2 at cutover Desktop clients buffer up to 30 s of unsent audio | — |
| Edge | plane | NGINX ×2: TLS, static assets, rate limits; `/v1/ws/*` → WS gateway (least_conn), `/v1/*` and `/email/*` (images that mail points at) → API; cabinet paths (`/app/*`, `/admin/*`, OAuth callback, `/unauthorized`) → the cabinet's static files; every other path → public site; handshake closed with 1013 when the plane is full. A stream layer in front of HTTPS on 443 routes by SNI (`ssl_preread`): `turn.gorbusha.tech` to LiveKit's TURN/TLS, every other name to the HTTP edge with the proxy protocol, so client addresses survive ([ADR 0072](../adr/0072-meetings-slice.md)) | 2 nodes |
| Public site | plane | Next.js: server-rendered and statically generated public pages — landing, pricing, documentation, blog, legal, help centre, shared-link pages with previews; real `404`; `sitemap.xml`, `robots.txt`. Reads data only from the API; holds no business logic, database connection or queue ([ADR 0021](../adr/0021-public-site-on-nextjs-cabinet-on-vite.md)) | N stateless processes |
| API | plane | FastAPI: cabinet, Leo (turns admitted, committed and streamed from their event logs; run by the agent workers), billing, companies and access policy, administration, presigned uploads, acquirer webhooks | N processes; one pool per database |
| WS gateway | plane | Live capture, voice, translation, ingest of room participant tracks from LiveKit egress. Meeting resume state lives in Redis; any process can resume any meeting | 250 meetings per process; 11–13 processes |
| Workers | plane | TaskIQ on Redis Streams, queues `critical`, `default`, `bulk`, `meeting`, `agent`: outbox relay, transcript queue drain, post-meeting pipeline, indexing, bank statement reconciliation; Leo's turns on `agent`, whose workers run at most 48 turns each and stop with a 200 s grace ([ADR 0068](../adr/0068-leo-agent-slice.md)) | processes per queue; one pool per database |
| Scheduler | plane | One process: periodic jobs from `schedule_runs`, due rows from `errands` and `proactive_triggers`. Only enqueues tasks | 1 |
| Valkey | plane | Task streams, transcript queue, locks, WS slots, meeting resume state, Leo run state (active and paused runs, run event logs, thread leases), circuit-breaker state. AOF every second, `noeviction`; a primary and a replica, each on its own disk, and three sentinels that promote the replica in about 6 s ([ADR 0126](../adr/0126-postgresql-and-valkey-hold-under-failure.md)) | 2 nodes + 3 sentinels |
| Valkey cache | plane | LRU cache only, a separate container on the Valkey image (`allkeys-lru`); losing it is harmless ([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)) | container |
| Qdrant | plane | Vector index: knowledge chunks and per-minute meeting windows. Payload: tenant, owner, access level, grantees. Derived; rebuilt from sources | 1 node |
| LiveKit | plane | SFU, egress (video recording; each participant's audio track to a file for the notes and live to the WS gateway), embedded TURN, which also relays the ciphertext of the messenger's one-to-one calls ([ADR 0112](../adr/0112-messenger-sync-delivery-and-server-owned-calls.md)); its own ephemeral Redis. Today on the one host with hard memory and CPU limits; the production machine is decided before launch ([ADR 0072](../adr/0072-meetings-slice.md)) | pinned versions |
| PostgreSQL | EU, own machine | The source of truth: every account, person, file pointer, order and projection, the directory and the platform tables; reached over the private network | primary + standby, WAL archive, PITR; PgBouncer on the plane |
| S3 | one private bucket | Files, recordings, exports, knowledge sources and the platform's objects; lifecycle rules. In Timeweb `ru-1` until the owner moves it to the EU before launch | — |
| AI providers | external | OpenRouter (including Jev decisions by TypeSafe AI and transcription of recordings with their speakers), OpenAI Realtime, Google Gemini Live, Mistral OCR — reached directly from the plane ([ADR 0043](../adr/0043-speech-providers-by-task.md), [ADR 0073](../adr/0073-recordings-transcribed-with-speakers-by-scribe.md)) | quotas per contract |
| Payments | external | TBank, CloudPayments, lava.top (cards); bank statement API (invoices) | — |
| Observability | plane + outside | Grafana stack: Prometheus (metrics), Loki (logs), Tempo (traces), Grafana (one pane); OpenTelemetry Collector; Alertmanager (Telegram); node exporter; uptime probes run outside the plane | single nodes, local disks with size caps |
| Delivery | GitHub | GitHub Actions builds the image from a green commit into a registry; `scripts/release.sh` deploys to staging, then to the plane | — |

### 4.3 Connections

| From → To | Kind | Deadline | Retry owner | Bound |
|---|---|---|---|---|
| Clients → Edge | HTTPS, WSS | handshake 5 s | client, reconnect with jitter | 50 req/s and 1 000 connections per IP; hashed build files (`/app/assets/`, `/app/wb/`) are not counted |
| Edge → API | HTTP | connect 2 s; response 30 s | edge, one retry for idempotent methods | 64 requests in flight per process; bodies ≤ 4 MB, larger ones only on listed routes; bodies above 256 KB share 32 MB per process, then 503 after 5 s ([ADR 0115](../adr/0115-every-wait-and-buffer-is-bounded.md)) |
| Edge → WS gateway | WSS, least_conn | handshake 5 s | client | 250 meetings per process; full → 1013 |
| Clients → LiveKit | WebRTC | connect 10 s | LiveKit client | participants per room: the owner's plan entitlement, at most 50 (4 on staging); video only for the speakers and the pinned, at most 6 tiles ([ADR 0072](../adr/0072-meetings-slice.md)) |
| LiveKit egress → bucket | each participant's audio track as a file in the bucket | from the participant's first unmute to their leaving | the sweep reconciles egress; a lost track marks the run partial | one job per speaking participant |
| LiveKit egress → WS gateway | participant audio track (PCM over WSS) | connect 5 s; lives while the participant is in the room | egress reconnects; on failure the notes come from the track files after the meeting | one track per speaker |
| WS gateway → AI | audio stream | connect 3 s; phrase max(15 s, 2 × duration) | WS gateway, one reconnect | provider session pool below the provider quota; over → `retry_later` |
| WS gateway → Valkey | transcript queue, resume state | 20 ms | none; without Redis the line is shown marked "not saved" and written to the DB directly | queue bounded by meeting length |
| WS gateway → PostgreSQL | transcript batch | 500 ms per batch | queue drain worker, keyed by (session_id, seq) | one batch in flight per process |
| API → PostgreSQL | SQL via PgBouncer | pool wait 2 s; statement 10 s, kept by the server and 2 s later by the client | none for writes; one retry for reads | pool 10 per process per database |
| API → directory | SQL | 300 ms; cached 60 s | none; cache on failure | sign-in, account opening, deletion only |
| API → Valkey | enqueue | 50 ms | outbox for money and email; 503 otherwise | stream ≤ 500 000; alert at depth 500 |
| Scheduler → Valkey | ticks | 50 ms | next tick | one tick per job in flight |
| Valkey → Workers | task stream | task deadline; lease 120 s with extension | broker: 5 deliveries, then dead-letter with alert | provider semaphore: 292 runs in flight |
| Workers → PostgreSQL | SQL | statement 60 s, and 2 s later the client | sweep of unfinished runs; ≤ 3 attempts per stage on every path | pool 5 per process per database |
| API, Workers → AI | chat, Leo, search, analysis | connect 10 s; stream stall 45 s; first piece 12 s while the route has another model and a person waits (ADR 0117); 120 s per analysis call | one retry before the first byte; breaker per (provider, model) with fallback along the caller's route (F6-C16); stage ≤ 3 attempts with effect key | provider-wide semaphore in Redis; retry budget 20% |
| API, Workers → connected providers | HTTPS, IMAP/SMTP, CalDAV with the person's grant (`connectors`' `ProviderSession`, [ADR 0075](../adr/0075-connections-on-own-oauth-core-without-nango.md)) | connect 3 s; read 15 s (downloads 60 s); token endpoint 10 s; outside any transaction | reads once with jitter; writes never, unless the provider takes an idempotency key; the provider's `Retry-After` shared by every process | the provider's quotas as GCRA limits per application, account or connection; a semaphore per provider; a breaker per provider counting only 5xx and timeouts |
| API, Workers → Qdrant | search, indexing | search 2 s; write 60 s | search: none (fallback to PostgreSQL keyword search); indexing: cursor sweep | 32 queries per process, 4 per tenant |
| Clients → S3 | presigned upload straight to the bucket; download through the edge, which streams the presigned object and adds `X-Content-Type-Options: nosniff` and `Content-Security-Policy: sandbox` ([ADR 0055](../adr/0055-object-key-layout-and-bucket-rules.md) point 8) | signature valid 15 min | client | size limit in the signature |
| API → Payments | checkout, charge | 20 s, outside any transaction | reconciliation every minute by order id | intent committed before the call |
| Payments → Edge | webhook | answer within 5 s, after commit | acquirer | row lock wait 5 s |
| Workers → bank | statement | 30 s | next hourly pass | one day of payments |
| Monitoring → Edge | uptime probe | 10 s | next probe | — |

## 5. Process model and code structure

- **One modular monolith, one image**, four process roles: `api`, `ws`, `workers` (per queue), `scheduler`. Leo's turns run as tasks of the `agent` queue in its own worker processes; the API admits a turn, commits it and streams its events from the run's log in Valkey, holding no run state ([ADR 0068](../adr/0068-leo-agent-slice.md) AG-D12).
- **Two web applications** beside it ([ADR 0021](../adr/0021-public-site-on-nextjs-cabinet-on-vite.md)): the cabinet in `frontend/` (Vite SPA, static files served by the edge) and the public site in `site/` (Next.js, its own image and process). Both follow the same feature-first layout; neither owns an API — the backend is FastAPI only.
- **Feature First** (vertical slices): `core/`, `features/<domain>/`, `composition/`, `entrypoints/`. A feature owns its data, application services, channels (HTTP, WS, tasks, consumers) and its README.
- A feature depends on another only through its `contracts`. Boundaries are enforced by import-linter contracts in CI.
- **Dependencies point one way** ([ADR 0119](../adr/0119-dependency-direction-is-enforced-everywhere.md)). Inside a slice: `module` → `channels` → `application` → `infrastructure` → `contracts` → `domain`; a lower layer that needs an upper one declares a port. No package or module takes part in an import cycle, in the backend and in the cabinet alike. import-linter and the cabinet's architecture test enforce it.
- **Every module is reached from a process.** A test walks the imports from the entrypoints and names each exception with its reason ([test_reachable_modules.py](../../backend/tests/architecture/test_reachable_modules.py)).
- The feature slices, each named for what it does in Gorbusha. A test keeps this list equal to `backend/src/gorbusha/features/`; a slice's README holds its scope, owned data, routes and Leo tools. The capabilities a later slice may bring are in the [slice map](../plan/SLICE_MAP.md) §4 ([ADR 0038](../adr/0038-feature-slices-derived-from-the-product.md)).
  - Accounts and access:
    - `identity` — accounts, sessions, directory, operator accounts, the export and deletion registry;
    - `workspaces` — supplier and store accounts with their profiles, members, positions and invitations, the access policies, audit;
    - `billing` — plans, entitlements, usage meters, subscriptions, acquirers, refunds.
  - Trade:
    - `catalog` — the suppliers' price lists, the merged catalogue, markup rules and the store market;
    - `orders` — a store's draft and the purchase order both sides see;
    - `sales` — a store's consumer sales by channel;
    - `inventory` — a store's own goods, stock and retail prices;
    - `invoices` — shareable links to order and sale invoices ([ADR 0111](../adr/0111-shareable-invoice-links.md));
    - `analytics` — the dashboards of a supplier, a store and the operator, from a daily projection;
    - `api_access` — API keys, the open API, webhooks and the Telegram bot ([ADR 0079](../adr/0079-gorbusha-api-access.md));
    - `shop_bot` — the public Telegram showcase of an account ([ADR 0081](../adr/0081-telegram-shop-bot.md)).
  - Communication and trust:
    - `messaging` — store–supplier conversations and calls in real time;
    - `notifications` — Web Push subscriptions, switches and the delivery queue ([ADR 0107](../adr/0107-pwa-and-web-push-notifications.md));
    - `support` — tickets between a person and the operator;
    - `complaints` — complaints about a supplier or a store, with evidence and sanctions.
  - Work tools:
    - `files` — files and folders, uploads, storage quota: the one path for bytes;
    - `notes` — recorded meetings: sessions, transcript storage, post-meeting pipeline, notes, share links (named `meetings` until ADR 0057);
    - `meetings` — Gorbusha video meetings: LiveKit rooms, recording, track ingest, broadcasts (named `rooms` until ADR 0057);
    - `tasks` — the one task store: boards, action items, Jira;
    - `calendar` — the account's events, series and reminders;
    - `mail` — the account's mailbox and Leo's reading of it ([ADR 0100](../adr/0100-mail-client-and-leo-reading.md));
    - `whiteboards` — boards drawn on together;
    - `connectors` — the registry of connected services and their grants, on Gorbusha's own OAuth core ([ADR 0075](../adr/0075-connections-on-own-oauth-core-without-nango.md)).
  - Leo:
    - `agent` — Leo's threads, runs, tools and Action Gateway;
    - `decisions` — Leo's Decision Layer: versioned policies over Jev, also used by other domains;
    - `memory` — Leo's long-term memory and personalization;
    - `capture` — Leo's voice mode (the WS gateway role, [ADR 0070](../adr/0070-leo-voice-on-gemini-live.md));
    - `studio` — model catalogue, defaults and role assignments, platform and user prompts, personal context.
  - Operations:
    - `alerting` — business events to the monitoring chat through Alertmanager, without personal data ([ADR 0052](../adr/0052-business-events-to-the-monitoring-chat-through-alertmanager.md)).

## 6. Data placement and residency

- **One database, one bucket** ([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)): every account, person, workspace, membership and platform record lives in the one PostgreSQL database; every object in the one bucket. Nothing is routed by country or by home.
- **Directory:** `email_hmac`, `user_id`, `state`, `version`. Sign-in finds the account by `HMAC(email)`; `directory_domains` maps a verified company email domain to its workspace. No personal data leaves the database, except the new-user leads of [ADR 0051](../adr/0051-new-user-leads-to-telegram-with-clay-enrichment.md): with the person's consent, name, email and country go to Clay and to the owner's Telegram.
- **Data without an owning account** (one copy, one writer; [ADR 0005](../adr/0005-data-without-owner-in-eu-home.md)): tariffs, promo codes, payment routes, exchange rates, the model registry and defaults, platform prompts and notes, MCP client registrations, admin mailings, provider error logs, desktop builds; telemetry without an account (product events before registration, anonymous client error reports), subject to the legal review in §22. Tables that reference them do so by id; a platform id is retired, never deleted.
- **One migration history** over the one schema.
- **Objects:** an object's bytes live in the bucket; its pointer row in the database. Keys do not name an account's location.
- **Derived copies:** meeting resume state and Leo's run state (Valkey), task payloads and vector index points. Retention ≤ 24 h in Valkey; index points live as long as their source.
- **AI providers:** a personal user consents in the product; a company customer consents in the contract as data operator, and Gorbusha processes on its behalf.

## 7. Tenancy and access control

- **Owner of a resource:**
  - personal resources — `user_id`, `org_id` empty;
  - account resources — `org_id` names the account; every active member of an active account reads them, and what they may do is decided by their permissions ([ADR 0123](../adr/0123-stores-pay-in-cash-and-access-follows-the-account.md)). The columns `access` and the table `resource_grants` of the earlier levels stay in the database and open nothing.
- Resources with account access: meetings, notes, folders, files, knowledge items, tasks. The policy is one predicate in the reading query, never copied.
- **A personal item** is its owner's alone. It reaches an account by moving into it, not by a share: the share records of earlier days open nothing.
- A public link is independent of company access: a meeting has at most one, on or off, with the owner's settings (transcript, names, comments, expiry); no password; a link that is off, expired, revoked or of a hidden meeting or owner does not resolve, with one answer for all of them; previews never show the title and the pages are not indexed (notes plan MT-D5).
- **One access policy** (feature `workspaces`) decides every read and write. Domains call it; they never compare owners themselves. The access check runs in the same query that reads the resource.
- **Access rights are never cached.** Content may be cached; the right to see it is checked on every access.
- **Row-level security** is the second line ([ADR 0053](../adr/0053-workspaces-access-rls-invitations-and-deletion.md)):
  - each transaction starts with `SET LOCAL app.org_id` (and `app.user_id`); the same statement turns JIT compilation off, since the policy's predicates make the planner overestimate short reads and compiling cost more than running them (notes plan step 7a: 74 of 106 ms for a library page);
  - policies on company-scoped tables reject foreign rows: a row is read when it has no company, belongs to the company of the scope, or belongs to a company the person is an active member of (`app_member_org_ids()`, once per statement, never cached); it is written only into the company of the scope;
  - tables that are personal by nature and never shared reject other people's rows (`user_id = app_user_id()`); shareable tables guard their personal rows by the access policy and the isolation tests; identity's account tables, read before a principal exists, have no policy;
  - migrations run as the migration role; cross-tenant sweeps switch to the `gorbusha_sweeper` role inside their transaction (`SET LOCAL ROLE`, one pool), only in the `workers` and `scheduler` roles, and read-only in the `agent` engineer command on the host, which lists Leo's donated evaluation cases (ADR 0053 point 2, amended by the owner on 2026-10-26).
- **Search and Leo:**
  - Qdrant filters by tenant (`o_<id>` or `u_<id>`) and by the requester's access;
  - every hit is re-checked against PostgreSQL before it is returned, because index payload lags access changes by seconds;
  - **Leo is one per person** ([ADR 0039](../adr/0039-one-account-per-person-with-workspaces.md)): it reads everything the person may access, in Personal and in every workspace they belong to; each read passes the access policy; every answer names its sources and the space each comes from; losing membership removes that workspace from Leo at once.
- **Roles:**
  - owner — everything, including billing and deletion;
  - admin — members, seats, settings, audit;
  - member — own and shared resources;
  - guest — in the model only; no screen gives this role.
  The last owner cannot leave.
- **Joining:** the admin opens an account with its owner ([ADR 0095](../adr/0095-accounts-opened-by-the-admin.md)); employees join by a one-time invitation link sent by email, bound to the invited address (written, not wired yet). A join above paid seats returns 402 and notifies the admins.
- **Member removal:** membership → `removed`; the workspace's access ends at the next request, because membership is checked in every reading query and the token carries no workspace roles; the person's sessions and Personal stay untouched; created content stays with the workspace, ownership transferred to an admin.
- **Audit:** every administrative action and access change writes `org_audit_events` in the same transaction. The application role has no UPDATE or DELETE on that table.
- **Enterprise sign-in** (SAML, OIDC, SCIM): not built now. The data model leaves room for a per-company identity provider.

## 8. Data model

### 8.1 Entities

| Entity | Representation | Identity | Ordering authority | Conflict rule | Durability point | Retention |
|---|---|---|---|---|---|---|
| Account | `users` | UUID, global | primary | one writer per row | commit before response | deletion request: hidden and sign-in closed at once, a sign-in within 7 days cancels; then erased through the registry and anonymised; directory row kept 30 days after erasure ([ADR 0045](../adr/0045-identity-sessions-registration-and-deletion.md)) |
| Directory entry | `directory_entries` | `email_hmac` PK; `user_id` unique | primary | unique index: one account per address | commit | 30 days after deletion |
| Workspace | `organizations` | UUID | seats and plan under a row lock | one writer | commit + audit event | the owner's delete hides it at once; cancellable for 7 days by the owner or the platform; then a deletion saga over every slice's company data; the owner can export it first. Unpaid: suspended when its trial ends, or 7 days after a failed renewal; deleted by the same saga after 90 days suspended, the owner warned 30, 7 and 1 day before ([ADR 0054](../adr/0054-billing-plans-payments-trials-and-refunds.md)) |
| Membership | `memberships` | (org_id, user_id); a person may belong to several workspaces | primary | only admins change roles; last owner stays | commit + audit event; removal ends access at the next request | row kept as `removed` |
| Access | `org_id` | the row's account | primary | the row moves to another account or becomes personal; revocation immediate with the membership or the account's status | commit | with the resource |
| Payment | `transactions`, `auto_charge_attempts`; outbox in the same transaction | UUID; acquirer order id; period key `subscription:date` | transaction row and subscription row locks | webhook replay stops at the lock and status | commit before acquirer ack and before the charge call; unknown outcome stays `charging` until reconciliation | never deleted |
| Company invoice | `org_invoices`; PDF in the bucket | invoice number from a sequence | primary | payment matched once by invoice number; unmatched → operator queue | payment, seats and audit in one transaction | never deleted |
| Transcript line | `transcript_segments`, monthly partitions by the month of the meeting's start, so the unique key is (session_id, seq) and a meeting lives in one partition | (session_id, seq); seq assigned by the server at phrase intake; `started_at` = phrase start | the WS process leading the meeting | replay of (session_id, seq) ignored; equal text is not a conflict | Redis transcript queue (AOF) before the frame is sent; the DB in 500 ms batches, `ON CONFLICT DO NOTHING` | with the meeting; partitions > 12 months exported to S3 |
| Pipeline run | `meeting_processing_runs`, stage state in JSONB | UUID; idempotency (session_id, source) | stage executed by the message lease holder | finished stages skipped; results upserted by natural keys | stage commit; the queue may be lost, the sweep restores from DB | with the meeting; audio ≤ 72 h |
| Cost | `provider_costs` (monthly partitions), credit ledger | UUID + effect key (run:stage:call or request id) | subscription row lock on debit | same effect key → no second row or debit | written by the provider port with the call result; live capture batched every minute | kept 5 years (402-FZ), then dropped with its monthly partition ([ADR 0041](../adr/0041-platform-services-replanned-from-the-product.md)) |
| Vector | Qdrant point | UUIDv5(source, window, build) | none — derived | overwrite by point id; tenant and access from request scope | commit of the source | with the source; full rebuild by cursor |
| File | S3 object + `storage_files`, or + `held_objects` for an object another slice's row holds, such as a task's attachment ([ADR 0064](../adr/0064-objects-other-slices-hold.md)) | UUID; key prefixed by owner (objects migrated from the draft keep their keys, [ADR 0006](../adr/0006-draft-bucket-becomes-russian-home-bucket.md)) | DB: pointer after upload completes; the object in the bucket ([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)), keys per [ADR 0055](../adr/0055-object-key-layout-and-bucket-rules.md) | objects immutable | multipart complete, then pointer commit | row, then object; orphans by lifecycle rules |
| Leo conversation | `agent_threads`, `agent_messages` (monthly partitions) | UUIDv7; one thread per scope (personal, workspace, hub) | one active run per thread (Valkey lease) | a second turn gets 409 or supersedes the running one | user message committed before streaming; answer committed at the end | until the user deletes the thread; a workspace's threads hidden when the person's membership ends and erased 7 days later unless it is restored ([ADR 0068](../adr/0068-leo-agent-slice.md)); tool payloads 30 days |
| Leo run state | LangGraph checkpoint and run event log in Valkey | run id | the run's lease holder | last checkpoint wins | Valkey AOF; loss fails the in-flight run, the conversation and pending actions survive in the DB | deleted at run end; ≤ 24 h |
| Leo action | `agent_actions` | UUIDv7; item key `action_id:index` | one conditional status update wins | `proposed → approved → executing → terminal`; a replayed item key returns the stored result | commit of each transition; an external effect sits between two commits, a crash leaves `outcome_unknown`, never retried | 30 days after a terminal state |
| Leo memory | `memory_facts` with a pgvector embedding ([ADR 0033](../adr/0033-vectors-pgvector-for-memory-qdrant-for-knowledge-and-meetings.md)), `memory_settings`, `memory_summaries`, `memory_refusals` ([ADR 0071](../adr/0071-leo-memory-slice.md)) | UUIDv7 | primary | a newer fact supersedes the older one | commit | decay and user controls; forgotten and superseded facts deleted a day later, once they can no longer be restored, a refusal leaving a trace without text for 90 days, and forget all deleting everything at once (MM-D9); a fact follows its source — hidden when the person leaves its workspace and erased after 7 days, erased with its meeting or workspace, and with its team chat's disconnection or message retention (ADR 0071) |
| Leo suggestion | `agent_suggestions`, `suggestion_deliveries`, `suggestion_feedback`; `proactive_triggers` | UUIDv7; dedup key per subject | triggers taken with `FOR UPDATE SKIP LOCKED` | one delivery per (suggestion, channel) | commit | suggestions 90 days; feedback 12 months |
| Leo records | `agent_runs`, `agent_decisions`, `agent_decision_outcomes` (monthly partitions; decisions carry no person id, [ADR 0069](../adr/0069-decision-layer-slice.md)) | UUIDv7 | primary | append-only; ids, numbers and codes, no text | commit, off the hot path; decision rows in batches per process and home | 90 days |
| Leo feedback | `agent_feedback`, `agent_eval_cases` ([ADR 0068](../adr/0068-leo-agent-slice.md)) | the answer's id | primary | the last rating wins; a case only with the person's `improve_models` consent and no workspace source | commit with the rating | a rating with its answer; a case erased with its rating, the consent, the thread or the account, and after 12 months |
| Model catalogue and platform prompts | `models_registry`, `model_defaults`, `platform_prompt_drafts`, `platform_prompt_versions` ([ADR 0074](../adr/0074-studio-slice.md)) | catalogue id (a slug of the OpenRouter id); version number | EU primary; publish and restore under the draft's row lock | one operator, last write wins on the draft; versions immutable; a default is enabled, standard and capable of its role; a tier the price proposes applies only when the admin confirms it, and nothing counted before is recounted | commit; every process reads a snapshot at most 60 s old | catalogue rows retired, never deleted; versions kept |
| A person's prompts and context | `user_contexts`, `prompt_templates`, `role_prompts`, `prompt_skills`, `model_role_assignments` ([ADR 0074](../adr/0074-studio-slice.md)) | UUIDv7; (user, role) | primary | last write wins; the active prompt's role is the prompt's by a composite key | commit before response; read on every resolution, never cached | until the person deletes them, or with the account |
| Voice conversation | `capture_voice_sessions` (monthly partitions); Gemini Live session on the WS process; exchanges in `agent_messages` with an `agent_runs` row of channel `voice` | UUIDv7 | one conversation per person (Valkey lock, extended every minute) | a second one is refused with 4409 | seconds written every minute and at the end; a crashed process loses at most a minute; counted against the plan's monthly minutes ([ADR 0070](../adr/0070-leo-voice-on-gemini-live.md)) | current and previous month |
| Errand and schedule | `errands`, `schedule_runs` | UUID; job name | `FOR UPDATE SKIP LOCKED` | errand runs only from `scheduled`; a job runs only if `last_run_at` is older than its interval | commit | finished errands after 24 h; failed errands kept 30 days, visible to the user |
| Event | `outbox_messages`, `processed_events` | event UUID = dedup key; (consumer, event_id) unique | primary | per-subscriber task; mark in the subscriber's transaction | commit with the effect | published rows after 7 days |
| Audit event | `org_audit_events`, monthly partitions | UUIDv7 | commit order | append-only | same transaction as the action | 12 months, longer by contract |

### 8.2 Rules

- Consistency follows the invariant:
  - money, rights, directory — strict, fail closed;
  - capture — availability first, lines go to the queue;
  - search and analytics — derived, may lag.
- High-volume tables:
  - UUIDv7 keys and monthly partitions: `transcript_segments`, `provider_costs`, `prompt_executions`, `usage_events`, `login_events`, `client_errors`, `agent_audit`, `agent_messages`, `agent_tool_results`, `agent_runs`, `agent_decisions`, `agent_decision_outcomes`, `org_audit_events`, `capture_voice_sessions`;
  - partitions are kept by core (`core/db/partitions`): each parent's migration registers its policy (months ahead, months kept) in `partition_policies`, and a daily tick creates partitions two months ahead and drops expired ones through a function owned by the migration role;
  - retention by dropping partitions, except `usage_events`: its tombstones count toward the lifetime Free quota and live as long as the account ([ADR 0007](../adr/0007-usage-tombstones-kept-for-lifetime-quota.md)).
- Time ([ADR 0058](../adr/0058-time-zones-the-persons-and-the-business-zone.md)):
  - moments are stored as `timestamptz` in UTC;
  - a person sees time in their zone — the profile's (`users.timezone`, saved from the browser and kept
    by the browser in the "Automatic" mode, fixed by a manual choice), the browser's when the profile has none; a value that
    is a calendar day (a due date, an invoice day) keeps its day in every zone;
  - every daily and monthly total the server keeps — revenue and payments, AI spend and its limits, usage periods,
    reports — counts its days and months in the business zone, a platform setting (`BUSINESS_TIME_ZONE`,
    `Europe/Moscow`), never in UTC, a browser's or a profile's zone; the admin panel shows dates in it, labelled "МСК".
- Every store is declared authoritative (with acknowledgement point, RPO, RTO) or derived (with source and cursor).
- Derived stores are rebuildable:
  - Qdrant — cursor `sessions.indexed_upto_seq` + build version;
  - context-graph projection — must not overwrite user decisions stored on facts.

## 9. Invariants

| id | Invariant |
|---|---|
| inv-1 | An email belongs to at most one account |
| inv-2 | Primary data exists only in the database and the bucket; derived copies per §6 |
| inv-3 | Entitlements fail closed; a paid period is never lost under concurrent confirmations |
| inv-4 | One charge per order and per renewal period; the acquirer is acknowledged only after the record is durable |
| inv-5 | Every grant (period, credits, reward) follows from exactly one successful transaction |
| inv-6 | A transcript line shown to the user is stored or recoverable; order inside a meeting is assigned by the server |
| inv-7 | A meeting that ended without an explicit end still reaches processing |
| inv-8 | A pipeline stage counts once; a retry creates no duplicate results |
| inv-9 | One external model call produces one cost row and at most one credit debit |
| inv-10 | A vector index is derived and rebuildable; a query never returns data the requester may not see |
| inv-11 | Bytes live only in the bucket, reachable only through their pointer; the storage quota is not exceeded |
| inv-12 | A writing agent action runs at most once, and only after confirmation unless it is reversible and the person allows such changes in a run that read nothing from outside ([ADR 0098](../adr/0098-leo-operational-assistant.md) LO-D1) |
| inv-13 | No money ceiling stops a meeting or standard transcription (unlimited-meetings promise) |
| inv-14 | An account's resource opens only for the active members of that account while it is active; checked on every access, never cached; search and Leo obey the same rule |
| inv-15 | A workspace and every member's account live in the one database |
| inv-16 | Active members ≤ paid seats |
| inv-17 | An administrative action or access change does not happen without an audit event in the same transaction |
| inv-18 | A listing's stock is the sum of its offers, its reserved stock the sum of held reservations; an order is sent whole or not at all ([ADR 0114](../adr/0114-trade-integrity.md)) |

## 10. Interfaces

| Interface | Transport | Idempotency | Deadline | Caller-visible result |
|---|---|---|---|---|
| Sign in | `POST /v1/auth/login`; directory lookup by HMAC(email) | lookup is a read | 300 ms directory + password check | token; directory down → sign-in by cache, account opening 503 |
| Live capture | `WSS /v1/ws/realtime`: audio frames → `transcript {seq, text, speaker}`; `hello` carries a protocol version | (session_id, seq); on reconnect the client sends the last seq and receives the gap | line on screen ≤ 2 s | `transcript` = queued durably; `transcription.busy` instead of silent drop; ≤ 3 recognitions in flight per connection; full plane → 1013; `server.shutdown` before deploy |
| End meeting | `POST /v1/me/sessions/{id}/end` → 202 `{run_id}`; `GET /v1/me/runs/{run_id}` | (session_id, source) returns the same run | 300 ms; notes p95 ≤ 10 min | PENDING → SUCCEEDED, PARTIALLY_COMPLETED or FAILED; a meeting the client never ended is closed 5 min after its last audio frame (pauses in speech do not close it), and every meeting at 6 hours, the person warned 10 minutes before; the shipped clients end with `PATCH /v1/sessions/{id}` `completed`, which starts the same run |
| Acquirer webhook | `POST /v1/billing/webhook/{provider}` | `external_id` unique | answer within 5 s, after commit | 2xx only after commit; 5xx → acquirer retries; reconciliation every minute |
| Upload | `POST /v1/me/uploads` → presigned part URLs; PUT to S3; `POST …/complete` | upload id; part replay overwrites | 300 ms for URLs; 15-min signature | READY with run id; REJECTED over size; abandoned uploads removed by lifecycle after 24 h |
| Invite and join | `POST /v1/workspaces/{id}/invitations` (email links); `POST /v1/workspaces/join {token}` or `{workspace_id}` for a verified domain | one-time token bound to the invited address; repeat returns the same membership | 300 ms | membership; 402 no seats|
| Share inside a company | each share record's own route (`PATCH /v1/workspaces/{id}/meetings/{meeting}`, `PATCH …/knowledge/{item}`), all through the one access policy | set-state | 300 ms | new access + audit event; 403 without right; revocation immediate |
| Company invoice | `POST /v1/billing/workspaces/{id}/invoices {seats, period, payer}` → number + PDF | invoice number; statement payment matched once | 2 s; seats active by the next business day | `paid`, `issued` or unmatched payment → operator alert after 24 h |
| Room transcription | LiveKit track egress → WSS to the WS gateway, one participant per stream | (session_id, seq) | line on screen ≤ 2 s | transcript per participant in the room owner's meeting with company access; live egress failure → the participants' track files analysed after the meeting |
| Leo turn and approval | `POST /v1/agent/threads/{id}/turns` → SSE with event ids; resume `GET /v1/agent/runs/{id}/events`; `POST /v1/agent/actions/{id}/approve` | `Idempotency-Key` per user message; approval by one conditional status update; item key `action_id:index` | platform overhead ≤ 500 ms (EU) | exactly one terminal event per run; 409 `thread_busy`; a write executes once or ends `outcome_unknown` ([ADR 0025](../adr/0025-leo-action-gateway.md), [ADR 0032](../adr/0032-leo-stream-protocol-v2.md)) |
| Account transfer | internal `POST /internal/transfers {user_id, to_home}`; saga steps as tasks | transfer id; each step checks journal and manifest | minutes per user | SUCCEEDED after manifest check and source purge; CANCELLED before the directory switch; RECONCILING if the target did not confirm |

**API contract rules:**
- OpenAPI 3.x is the contract between backend, web and native clients.
- Changes are additive only; unknown fields and frame types are ignored by clients.
- Collections use cursor pagination with a maximum page size. This includes meeting transcript, map and model executions. One page shape everywhere: `{items, next_cursor}`; an opaque cursor per collection over a keyset sort key; `limit` 1–100, default 50, unless the collection declares other bounds; a limit outside them or a foreign cursor is 422. Native routes keep their shipped shapes (nfr-12): the native `GET /v1/me/sessions` stays a bare array with `limit` and `offset` over the person's newest 200 meetings.
- An unsafe write that a client may retry takes an `Idempotency-Key`; the key, bound to the account, and the request's fingerprint go into the effect-key ledger (`effect_keys`) in the effect's transaction. A retry returns the stored outcome and writes nothing; the same key with another request is 422. Item keys of Leo actions and effect keys of provider costs use the same ledger.
- One error envelope everywhere: `{"error": {code, request_id, …}, "detail": …}`, where `detail` keeps the shape shipped clients read ([ADR 0008](../adr/0008-error-envelope-with-compatible-detail.md)).
- A snapshot test covers public routes and the full set of WebSocket frame types.

## 11. Critical flows

1. **Live meeting.**
   1. Client → Edge → least-loaded WS process.
   2. WS → AI: audio → text.
   3. WS assigns `seq` and appends the line to the Redis transcript queue (AOF).
   4. The frame is sent to the client.
   5. The line is drained to the database in a batch within 500 ms.
2. **Room transcription.**
   1. Participants → LiveKit (WebRTC).
   2. Egress writes each participant's audio track to a file in the bucket and streams it to the WS gateway.
   3. The live path is the same as the live meeting; the speaker is the track's participant.
   4. The transcript, the call's chat and the board's picture are saved in the room owner's meeting with company access; the track files give the meeting's transcript after the call, speaker by speaker, without diarization.
3. **Post-meeting analysis.**
   1. End command, the silence sweep 5 min after the last audio, or the 6-hour ceiling.
   2. Run row committed; stage task enqueued.
   3. The worker executes the stage under a lease: AI call with effect key, results upserted, cost row written by the provider port.
   4. Next stage enqueued.
   5. Notes committed; index windows written to Qdrant by cursor.
4. **Sign in.**
   1. Client → Edge → API → directory `HMAC(email)` → account.
   2. Password checked.
   3. Token issued.
5. **Open a colleague's meeting.**
   1. API: `SET LOCAL` company and user.
   2. One query reads the meeting and checks its access level; RLS applies.
   3. Search: Qdrant filter by tenant and access, then hits re-checked in PostgreSQL.
6. **Card payment.**
   1. API commits a pending transaction.
   2. Acquirer called outside the transaction.
   3. Webhook: lock the transaction row → mark success → extend the subscription under its row lock → outbox (receipt email, rewards) → commit → answer 2xx.
7. **Invoice payment.**
   1. API commits the invoice and stores the PDF in the bucket.
   2. Hourly worker reads the bank statement and matches by invoice number.
   3. One transaction: invoice paid + seats extended + audit event.
8. **Database link lost.**
   - Users get 503 on cabinet, payment and Leo; live meetings continue and the transcript queue drains after recovery.
   - Live meetings continue; lines accumulate in the Redis queue and drain after recovery.
   - Alert from the external probe.

## 12. Async work and scheduling

- **TaskIQ on Redis Streams.** Queues: `critical` (money, email), `default`, `bulk`, `meeting`, `agent` (Leo's turns; never retried automatically, a lost run is swept as failed; [ADR 0068](../adr/0068-leo-agent-slice.md)). Every task declares a deadline, queue and retry policy.
- **Events:**
  - written as `outbox_messages` in the transaction of the effect;
  - the relay enqueues one task per subscriber; a tick every 5 s drains in passes of 100 while each pass claims a full batch, within a 15 s budget;
  - the subscriber writes `processed_events (consumer, event_id)` in its own transaction, so redelivery is harmless; a subscription runs in the one database, and then mark and effect commit together there; it may also name, from the event, the person and company whose rows its effect writes — a departed member in the workspace they left — so row-level security admits exactly those rows in the same transaction, never the sweep role, which only reads ([ADR 0067](../adr/0067-a-delivery-runs-in-the-scope-its-event-names.md));
  - events carry no personal data.
- **Delayed actions (errands):** a row with `run_at`; the scheduler enqueues due rows (`FOR UPDATE SKIP LOCKED`) and records the run.
- **Proactive time triggers:** `proactive_triggers` rows with `run_at`, enqueued by the scheduler the same way. Otherwise Leo's initiative starts from outbox events and user-state transitions, never from scans over all users ([ADR 0027](../adr/0027-leo-event-driven-proactivity.md)).
- **Periodic jobs:** `schedule_runs.last_run_at`. A missed interval runs once on start, not as a backlog.
- **Provider-wide concurrency:** a semaphore in Redis per provider, not per process.
- **Revisit triggers:**

| Mechanism | Revisit when |
|---|---|
| Event delivery through the outbox and TaskIQ | a consumer outside the application process; or sustained > 20 events/s, or ticks cut by the drain budget (`gorbusha_outbox_relay_budget_exhausted`); or a new consumer needs history older than 7 days |
| Delayed actions as `errands` rows | a scenario with three or more steps that waits for external events with compensations |

## 13. Resilience

### 13.1 Single points of failure

- The compute plane is shared by both jurisdictions; processes inside it are duplicated.
- The database and its private-network link; losing it stops the cabinet, payments and Leo.
- Valkey: task streams, transcript queue, meeting state. A failed primary is replaced by the replica; both share the plane's host ([ADR 0126](../adr/0126-postgresql-and-valkey-hold-under-failure.md)).
- The S3 bucket: uploads and downloads.
- EU DB as directory primary: account opening depends on it.
- The access policy: one module for all checks, covered by isolation tests on every read path and by RLS.
- One operator.

### 13.2 Degradation

| Failure | Behaviour |
|---|---|
| Database link lost or silent | 503 with `Retry-After` on cabinet, payment, Leo, at the latest 2 s after the statement limit of each exchange. Live meetings continue; the queue drains after recovery |
| The DB slow | Held connections grow; the API sheds load past the pool wait |
| AI provider slow or down | Breaker opens; retries within a 20% budget; the meeting continues without recognition, marked in the UI |
| Plane full | Handshake 1013; clients retry with jitter |
| Slow or hostile clients at the edge | Their bodies wait on disk within connection limits; everybody else is served as usual |
| Directory unavailable | Sign-in by cache, running sessions by token, account opening 503 |
| Redis unavailable | Capture continues; lines are shown marked "not saved" and written to the DB directly; expensive AI operations fail closed (kill switch treated as engaged); unlimited meetings unaffected |
| LiveKit egress down | The call goes on; live notes stop; the track files written so far are analysed after the meeting, and a participant without a file is missing from the notes, which say so |
| Bank API down | Invoices issued; crediting waits for the next pass; seats stay active until the end of the paid period + 7 days |
| Index lags an access change | Hits re-checked against the DB; revoked content is not returned |

### 13.3 Recovery

- DB node loss → standby promotion ≤ 15 min.
- Loss of both nodes → PITR ≤ 4 h. The 1-hour target (nfr-3) covers one node.
- Quarterly restore drill of the database into an isolated instance, with invariant checks and the achieved RPO and RTO recorded.
- Qdrant full rebuild every six months from sources.
- Redis loss → the last second of the transcript queue is lost. The pipeline is restored by the sweep from the DB; events and email are restored from the outbox.
- The plane is stateless: redeploy the previous image from the registry.
- Account transfer is reversed by the same saga.

### 13.4 What breaks first

1. Database connections and pool occupancy.
2. The provider quota for concurrent recognition sessions.
3. Audio bandwidth of the plane at the top of the hour.

### 13.5 Capacity rules

- WS and worker process counts are configuration: reserve N+2, review at 70% of the per-process limit.
- Revisit the capacity model when the peak exceeds configured capacity more than once a month, or more than 20 WS processes are needed (≈ 5 000 concurrent meetings, ≈ 19 000 DAU).
- Sharding the DB: not before 100 000 DAU or a primary DB above 300 GB after moving vectors out.

## 14. Engineering rules

1. **Database sessions:**
   - the session commits before the HTTP response is sent;
   - no external call (AI, acquirer, S3) inside an open transaction.
2. **Connection pools:**
   - exactly one pool per process per database;
   - the sum of pools of all processes, including release overlap, stays under the server limit through PgBouncer.
3. **Money:**
   - acknowledge after commit;
   - period changes only through one function that locks the subscription row (`FOR UPDATE` with `populate_existing`);
   - side effects through the outbox.
4. **Cost:** every external model call goes through the provider port, which writes the cost row with an effect key. No direct provider clients outside it.
5. **Transcript:**
   - identity is (session_id, seq);
   - every failed write is logged and counted — no silent `except`.
6. **Pipeline retries:** the attempt limit applies on every re-entry path (redelivery, stale sweep, manual).
7. **Account deletion:**
   - one registry covers every table, every object-storage prefix and every external grant (`connectors`' OAuth grants, revoked at the provider where it allows, [ADR 0075](../adr/0075-connections-on-own-oauth-core-without-nango.md));
   - the deletion event carries only ids.
8. **Object storage:**
   - explicit connect/read timeouts and a bounded retry policy;
   - no DB session held across storage calls.
9. **Task compatibility:**
   - new task arguments are optional;
   - consumers are deployed before producers;
   - an unknown task is an alert, not a silent drop.
10. **Configuration:**
    - Redis role addresses come from one config source;
    - scheduler loops run only in the scheduler process — the default is off;
    - all configuration comes from environment variables.
11. **Operations:**
    - every container has log rotation;
    - disk alert at 80%;
    - the release removes old images and keeps the previous one for rollback.
12. **Architecture tests:** import-linter contracts (features meet through contracts, slice layers, no cycles), the reachability of every module, the cabinet's architecture test, the route and WS frame snapshots and the isolation test per read path are CI gates.
    A suppressed rule states its reason beside it; [check_repository.py](../../scripts/ci/check_repository.py) rejects one without.
13. **Telemetry:**
    - trace context crosses every boundary: HTTP, WS, tasks, outbox events, egress;
    - telemetry never blocks a request;
    - no personal data or meeting text in logs, spans or metric labels.
14. **LLM-facing text:** prompts, tool descriptions and tool results are English only.

## 15. Security

- Access token: user id, `token_version`, token type and key id; no company or workspace claim (ADR 0039, [ADR 0045](../adr/0045-identity-sessions-registration-and-deletion.md)). Bans and revocations reach live access tokens through account-state markers in Valkey, not a database read per request.
- Refresh sessions are revocable by version bump.
- Rights are not cached.
- RLS on company-scoped tables.
- SQL written by a person or by Leo calls only functions of a closed list; a function with its owner's rights fixes its `search_path` with `pg_temp` last ([ADR 0116](../adr/0116-sql-console-closed-function-list.md)).
- The application role cannot modify the audit log.
- Secrets only from the environment. Tokens, passwords and keys are never logged.
- Connections leaving the plane are encrypted: the database with `sslmode=verify-full` or a private-network address, the bucket over HTTPS, the managed Valkey over TLS (`rediss://`), or in plain text only at a private-network IP address while Timeweb offers no TLS ([ADR 0042](../adr/0042-valkey-without-tls-inside-the-private-network.md)); staging and production refuse to start otherwise, under one gate that also keeps the API docs off (F1 audit OD-7). The Redis cache stays inside the plane.
- Recording and transcription are visible to all participants (indicator; consent at room entry).
- Signatures of acquirer webhooks are checked before parsing the body.
- Directory HMAC secret is stored outside the database.

## 16. Observability

Goal: for every user journey, answer "what is happening now and why" within minutes, and prove continuously that the invariants hold. Telemetry is kept short-term; it is not an archive.

### 16.1 Signals and stores

| Signal | Source | Transport | Store | Retention |
|---|---|---|---|---|
| Metrics | HTTP RED metrics recorded by the request boundary from the route FastAPI has already matched, under the OpenTelemetry semantic conventions for HTTP servers: `http_server_request_duration_seconds{http_request_method, http_route, http_response_status_code, url_scheme, error_type}` ([ADR 0012](../adr/0012-http-metrics-in-the-request-boundary.md)); scheduler loops under OpenTelemetry's naming rules; application metrics (RED per route template, queues, pools, WS slots, provider sessions); node, nginx and blackbox exporters | scrape | Prometheus | 30 days, size cap |
| Logs | structlog JSON on stdout | OpenTelemetry Collector (filelog → OTLP/HTTP) | Loki, single binary, local filesystem | 14 days, size cap |
| Traces | OpenTelemetry SDK: FastAPI, SQLAlchemy/psycopg, HTTPX, Redis, TaskIQ, WS sessions | OTLP → OpenTelemetry Collector (tail sampling) | Tempo, single binary, local storage | 7 days |
| Client telemetry | web and desktop errors, Web Vitals, WS reconnects | API endpoint → logs | Loki | 14 days |
| Product facts | analytics events | outbox → analytics | PostgreSQL | analytics policy |

- One pane: Grafana with Prometheus, Loki and Tempo data sources — one ecosystem, native links between signals:
  - metric panel → trace through exemplars;
  - trace → its logs in Loki by `trace_id`;
  - log line → its trace through a derived field on `trace_id`.
- Log-based alerts are Loki ruler rules sent to the same Alertmanager.
- The application never waits on telemetry. The collector buffers with a bound and drops on overflow; drops are counted.

### 16.2 Correlation

- Trace context is propagated through HTTP, WS sessions, TaskIQ task headers, outbox events (trace id stored with the event) and the LiveKit egress stream.
- Every log line carries `trace_id`, `span_id`, `request_id`, and where known `org_id`, `user_id`, `session_id`.
- Every error returned to a client carries `request_id`, shown in the UI for support.

### 16.3 SLOs per journey

Alerts page on error-budget burn (fast and slow windows), not on causes.

| Journey | SLI | Objective |
|---|---|---|
| Sign-in | successful sign-ins / attempts; latency | 99.9%; p95 ≤ 300 ms |
| Live capture | end of phrase → line on screen; sessions refused with 1013 | p95 ≤ 2 s; refused < 1% |
| Post-meeting | meeting end → notes ready; runs FAILED | p95 ≤ 10 min; failed < 1% |
| Payment | webhooks answered 2xx after commit; checkout success | 100%; 99.9% |
| Cabinet API | read latency | p95 ≤ 300 ms |
| Leo | platform overhead per turn | ≤ 500 ms (EU) |
| Leo | runs failed for platform reasons | < 1% |
| Leo | approved actions executed, or failed with a code, within 30 s | ≥ 99% |
| Leo | proactive precision: acted on or rated useful ÷ delivered | tracked, not paged |

### 16.4 Invariant monitors

Each of these counters must stay at zero; any non-zero value pages.

| Monitor | Invariant |
|---|---|
| Transcript lines shown but not stored, checked per meeting at close | inv-6 |
| Payment acknowledged without a committed row, found by reconciliation | inv-4 |
| Provider calls without a cost row (provider port counter vs `provider_costs`) | inv-9 |
| Unknown task names dropped by workers | §14 rule 9 |
| Outbox events older than 5 min | events delivered |
| Dead-letter entries | inv-8 |
| Leftovers found by the post-deletion check of an account or company | nfr-13 |
| Directory entries without an account, older than 10 min | inv-1 |
| Access-policy decisions that disagree with RLS in the isolation self-test | inv-14 |
| Workspaces whose members and pending invitations exceed their paid seats | inv-16 |
| A Leo action item executed twice, or executed without approval | inv-12 |
| An initiative suggestion delivered inside quiet hours | [ADR 0027](../adr/0027-leo-event-driven-proactivity.md) |
| Leo memory written for a user with memory switched off | [ADR 0030](../adr/0030-leo-memory-v2.md) |

### 16.5 Dashboards

- One per journey (§16.3).
- One per process role: rate, errors, duration; event-loop lag, pool occupancy, WS slots, queue depth and age.
- Database: latency, pool occupancy.
- One per AI provider: latency, errors, session pool, cost per hour.
- Per company and per user: through logs and traces, never through metric labels.

### 16.6 Alerting

- Page (Telegram via Alertmanager): SLO burn and invariant monitors. Every page links to a Grafana panel and a runbook.
- Ticket, not page:

| Signal | Threshold |
|---|---|
| Disk | 80% |
| Pools | 70% occupancy |
| Oldest pipeline run | 10 min |
| Transcript queue | depth and age |
| Provider session pool | occupancy |
| Database link | latency |
| Unmatched bank payments | 24 h |
| Telemetry drops | > 0 |
| Uptime | external probe |

### 16.7 Cardinality, sampling, volume

- Metric labels are bounded: role, route template, HTTP method from a closed set, status class, queue, provider. User, company and session ids appear only in logs and traces.
- Loki labels are bounded too: `service`, `role`, `level`. `trace_id`, `request_id`, `user_id`, `org_id`, `session_id` go to structured metadata, never to labels. A search by one of them is bounded by a time range — usually the range of the trace it came from.
- Traces: keep 100% of errors and of requests slower than their SLO, 5% of the rest (tail sampling in the collector).
- Logs: INFO by default; DEBUG only through a time-limited switch for one company or user.
- Volume at the design point (estimate): logs ≈ 20 M lines and ≈ 8 GB raw per day, ≈ 1–1.5 GB/day stored in Loki, cap 30 GB. Traces ≈ 140 000 per day, ≈ 10 GB for 7 days in Tempo. Prometheus cap 20 GB.

### 16.8 Privacy

- Telemetry lives in the EU plane.
- No personal data, meeting text, transcript lines, prompts or tokens in logs, span attributes or metric labels — only ids.

## 17. Delivery and operations

- **Release:**
  - GitHub Actions builds the image from a green commit and pushes it to the registry;
  - `release.sh` deploys the registry image to staging, then to the plane;
  - no build on production hosts;
  - production secrets are not available to development sessions.
- **Migrations** let queries through: an index on a table in use is built concurrently, a constraint is added `NOT VALID` and validated later, and a refused lock is retried ([ADR 0126](../adr/0126-postgresql-and-valkey-hold-under-failure.md)); a test holds every revision to it.
- **Order:** expand-only migrations applied by one release → task consumers → API → WS (drain with `server.shutdown`, up to 600 s).
- **Leo's turns across a release** ([ADR 0068](../adr/0068-leo-agent-slice.md)): the agent workers are handed over without a gap — the new one takes runs before the old one gets SIGTERM — and the old one finishes its runs within a 200 s stop grace; the API keeps its 30 s, and its clients resume their streams from the run's log on the new API.
- **Restore:** quarterly drill; runbooks written.
- **Pinned versions** for LiveKit, egress and coturn; they are updated by the common release.
- **Companies:**
  - bank statement reconciliation hourly;
  - unmatched payments → operator queue;
  - audit export on request by a company admin.

## 18. Technology stack

### 18.1 Base

| Area | Technology | Version | Purpose |
|---|---|---|---|
| Backend | Python | 3.14 | Backend language |
| Backend | FastAPI | latest stable | Async API |
| Backend | Pydantic | v2 | Schemas, validation, DTOs |
| Backend | pydantic-settings | latest stable | Configuration |
| Backend | SQLAlchemy (async) | 2.x | ORM and database access |
| Backend | Alembic | latest stable | Migrations |
| Backend | uv | latest stable | Package and project management |
| Backend | HTTPX | latest stable | Outbound HTTP calls |
| Backend | import-linter | latest stable | Architecture boundary checks |
| Frontend | React | 19.3 | UI |
| Frontend | TypeScript | latest stable | Typing |
| Frontend | Vite | latest stable | Build and dev tooling of the cabinet |
| Frontend | Next.js | latest stable | Public site: server rendering and static generation ([ADR 0021](../adr/0021-public-site-on-nextjs-cabinet-on-vite.md)) |
| Frontend | npm | — | Package management and scripts |
| Data | PostgreSQL | latest supported | Source of truth |
| Data | Qdrant | latest stable | Vector database, RAG |
| Data | Redis | latest stable | Cache, locks, rate limits, ephemeral state |
| Data | S3-compatible storage | — | Files, recordings, documents |
| Async work | TaskIQ | latest stable | Background jobs and workers |
| AI | Leo | — | Gorbusha's AI agent |
| AI | LangGraph | latest stable | Agent orchestration, stateful workflows |
| AI | MCP | latest spec | Tool and external-agent integration |
| Observability | structlog | latest stable | Structured logging |
| Observability | OpenTelemetry | latest stable | Tracing and metrics |
| Testing | pytest, pytest-cov | latest stable | Tests and coverage |
| Testing | Hypothesis | latest stable | Property-based tests |
| Code quality | Ruff | latest stable | Lint and formatting |
| Code quality | mypy | latest stable | Static typing |
| Code quality | Radon, Vulture | latest stable | Complexity, dead code |
| Security | Bandit, Semgrep | latest stable | Security and code-pattern checks |
| Security | pip-audit | latest stable | Dependency vulnerabilities |
| Infrastructure | Docker, Docker Compose | latest stable | Containers; local and single-server orchestration |
| Infrastructure | NGINX | latest stable | Reverse proxy, TLS, static assets |
| Infrastructure | GitHub Actions | — | CI/CD |
| Contracts and docs | OpenAPI | 3.x | Contract between backend, frontend and clients |
| Contracts and docs | ADR | — | Record of architectural decisions |

### 18.2 Beyond the base

Versions are the latest stable releases as of 2026-09-30, the starting point for v2; the draft's versions are not carried over. Exact versions are pinned in the lock files and image tags and change only through a deliberate upgrade. Managed services run the provider's version; native clients are outside the rewrite.

| Area | Technology | Version | Purpose |
|---|---|---|---|
| Backend | Starlette | paired with FastAPI | ASGI toolkit under FastAPI |
| Backend | Uvicorn | 0.54.0 | ASGI server, one process per container |
| Backend | uvloop | 0.23.0 | Event loop of every backend process |
| Backend | psycopg (`psycopg[binary]`) | 3.3.6 | PostgreSQL driver; statements unprepared, one round trip each behind PgBouncer in transaction mode ([ADR 0013](../adr/0013-psycopg-driver-behind-pgbouncer.md)) |
| Backend | pgvector | 0.5.0 | Vectors of Leo's memory in the database; knowledge and meeting windows stay in Qdrant ([ADR 0033](../adr/0033-vectors-pgvector-for-memory-qdrant-for-knowledge-and-meetings.md)) |
| Backend | Own task broker on TaskIQ's `AsyncBroker`, streams in Valkey through redis-py | — | One stream per queue holding only unfinished tasks: enqueue within 50 ms or 503, lease renewal, retries as delayed redeliveries, at most 5 deliveries, dead letter; replaces taskiq-redis, whose broker built its own pool, had no deadline or delivery limit and trimmed unfinished tasks ([ADR 0016](../adr/0016-own-task-broker-on-valkey-streams.md)) |
| Backend | websockets | 16.1.1 | Streaming connections to AI providers; held below 17 by google-genai |
| Backend | google-genai | 2.30.1 | Gemini Live client |
| Backend | aiosmtplib | 5.1.3 | SMTP client of the mail relay: implicit TLS or STARTTLS with certificate checks, one login per mailbox |
| Backend | Jinja2 | 3.1.6 | Mail templates: HTML with autoescape and a plain-text part from one body, strict undefined values |
| Backend | python-multipart | 0.0.32 | The native import's `multipart/form-data` body parsed as it arrives, streamed to the bucket without a disk copy (notes step 9b) |
| Backend | FFmpeg (`ffmpeg`, `ffprobe`), Debian packages of the runtime image | 7.1.5 | Recordings read, measured and cut as subprocesses under `prlimit`, without network, on allowed formats (meetings MT-D10) |
| Backend | aiobotocore | 3.9.2 | S3 client for the one bucket ([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)); replaces aioboto3, whose latest release pins aiobotocore 2.25.1 and botocore of October 2025 ([ADR 0015](../adr/0015-aiobotocore-instead-of-aioboto3.md)) |
| Backend | livekit-api, livekit-protocol | 1.2.2, 1.1.29 (meetings A2) | Video rooms and egress control |
| Backend | Own HTTP metric on prometheus-client, recorded by the request boundary under OpenTelemetry's HTTP semantic conventions | 0.26.0 | RED metrics per route template; replaces prometheus-fastapi-instrumentator, which matched every request against the whole route table a second time and let a raw path and a client's method into labels ([ADR 0012](../adr/0012-http-metrics-in-the-request-boundary.md)) |
| Backend | Own GCRA limiter on redis-py, state in Valkey | — | Request rate limits; replaces slowapi, whose storage is synchronous ([ADR 0011](../adr/0011-rate-limits-gcra-in-valkey.md)) |
| Backend | bcrypt, PyJWT, cryptography | 5.0.0, 2.15.1, 50.0.2 | Passwords and tokens |
| Backend | pypdf, python-docx, openpyxl, python-pptx, striprtf | — | Knowledge-base document parsing |
| Backend | tiktoken, rank-bm25, networkx | — | Token counting, keyword search, context graph |
| Testing | pytest-asyncio | 1.4.0 | Async tests |
| Testing | aiosmtpd | 1.4.6 | SMTP server inside the test process: keeps received mail, answers with scripted codes |
| Code quality | python-doctor | — | Backend code-health gate |
| Data | PostgreSQL, own machine in the EU, private network | 19 | The one database ([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)) |
| Data | PgBouncer | transaction mode | Connection pooler in front of each database |
| Data | PostgreSQL row-level security | — | Second line of tenant isolation for companies |
| Data | Valkey with Sentinel | 9.1 | Task queues, transcript queue, locks, meeting state, Leo run state: two nodes and three sentinels on the plane ([ADR 0126](../adr/0126-postgresql-and-valkey-hold-under-failure.md)) |
| Data | Valkey, container | 9.1 | Local LRU cache |
| Data | S3 Timeweb ru-1 | — | The one private bucket; moves to an EU provider before launch ([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)) |
| Realtime and integrations | LiveKit server, egress, coturn | v1.13.11, v1.15.0 (meetings A2); coturn pinned when added | Video rooms, recording, per-participant tracks to the ws gateway, TURN |
| Realtime and integrations | Own OAuth core of `connectors` (no Nango) | — | OAuth 2.0 with PKCE to every connected provider; tokens under core's Fernet key ring; refresh, revocation, provider limits, health ([ADR 0075](../adr/0075-connections-on-own-oauth-core-without-nango.md)) |
| Realtime and integrations | Web Push (VAPID) | — | PWA notifications |
| Realtime and integrations | SMTP (Timeweb), two mailboxes | — | Email: account mail from one mailbox, notifications and newsletters from the other; Mailpit 1.31.5 stands in locally |
| Realtime and integrations | Cloudflare Turnstile | — | Form protection: every sign-in, the cabinet's and the admin's, verified by Siteverify, one use per token ([ADR 0095](../adr/0095-accounts-opened-by-the-admin.md)) |
| AI providers | OpenRouter | — | Chat, vision, embeddings (`google/gemini-embedding-2` for memory and, by default, knowledge — [ADR 0071](../adr/0071-leo-memory-slice.md)), rerank, web search (the `exa` engine of its server tool: the pages' own addresses and passages, whatever the model), transcription of recordings with their speakers by `elevenlabs/scribe-v2` ([ADR 0043](../adr/0043-speech-providers-by-task.md), [ADR 0073](../adr/0073-recordings-transcribed-with-speakers-by-scribe.md)) |
| AI providers | Jev (TypeSafe AI) through OpenRouter's Decisions API | `typesafe/jev-1.13`, pinned | Leo's Decision Layer: typed, calibrated decisions behind versioned policies with deterministic fallbacks ([ADR 0026](../adr/0026-leo-decision-layer-on-jev.md)) |
| AI providers | OpenAI Realtime | — | Streaming speech recognition of live meetings (gpt-live-transcribe, gpt-realtime-whisper) |
| AI providers | Google Gemini Live | — | Simultaneous translation (gemini-3.5-live-translate-preview, gemini-3.8-live as interpreter), voice assistant |
| AI providers | Mistral OCR | — | Document OCR |
| Payments | TBank, CloudPayments, lava.top | — | Card acquiring in RUB and foreign currency, incl. PayPal |
| Payments | Bank statement API | — | Reconciliation of company invoices; bank not chosen |
| Payments | Invoices, acts, UPD | — | Closing documents for Russian legal entities |
| Infrastructure | certbot, Let's Encrypt | 5.8.0 | TLS certificates; CA keys are pinned in shipped clients |
| Infrastructure | scripts/release.sh | — | Zero-downtime deploy of the CI-built image |
| Infrastructure | Container registry, staging | — | Built images; checks before production |
| Observability | Prometheus, Alertmanager, blackbox exporter, nginx exporter | 3.15.0, 0.34.1, 0.28.0, 1.5.3 | Metrics, Telegram alerts, external probes |
| Observability | node exporter | — | Host metrics and disk alert |
| Observability | OpenTelemetry Collector (contrib) | latest stable | One pipeline for logs and traces; tail sampling; bounded buffer |
| Observability | Loki | latest stable | Log store, 14 days on local filesystem with a size cap; alerts via ruler |
| Observability | Tempo | latest stable | Trace store, 7 days on local storage |
| Observability | Grafana | latest stable | One pane for metrics, logs and traces |
| Frontend | TanStack Query, React Router, Zustand | 5.104.0, 8.4.0, 5.0.15 | Data fetching, routing, state |
| Frontend | use-intl (cabinet), next-intl (public site) | 4.14.8 (cabinet) | 16 languages, ICU messages; replaces i18next ([ADR 0021](../adr/0021-public-site-on-nextjs-cabinet-on-vite.md)) |
| Frontend | Vite, @vitejs/plugin-react with React Compiler | 8.3.1, 6.1.1 | Build and dev server of the cabinet |
| Frontend | TypeScript (cabinet) | 5.9.3 | Type checking; 7.x waits for the tools that use the compiler's JavaScript API ([F2 plan](../plan/packages/F2-frontend-foundation.md) §5) |
| Frontend | openapi-typescript, openapi-fetch | 7.13.0, 0.17.0 | Client types and calls generated from the backend's OpenAPI document |
| Frontend | MSW | 3.0.1 | Mocks of the API in development and tests only |
| Frontend | livekit-client, Excalidraw | current stable when added (meetings A10, A11b) | Video calls, the room's whiteboard; each loaded only on its route or when the board opens ([ADR 0072](../adr/0072-meetings-slice.md)) |
| Frontend | Leaflet | 1.9.4 | The messenger's map for choosing and viewing a place, loaded when it is opened ([ADR 0113](../adr/0113-delete-for-me-and-the-map.md)) |
| Frontend | Tailwind CSS, Mermaid | 4.3.3, 12.0.0 | Styles; diagrams in answers |
| Frontend | Vitest, react-doctor | 5.0.3, 0.9.17 | Tests; React code-health gate |
| Clients | macOS, iOS: Swift, SwiftUI, WhispererKit | Swift 6 | Apple desktop and mobile clients |
| Clients | Linux: Swift, WhispererKit, GTK 4, PipeWire | Swift 6 | Linux desktop client |
| Clients | Windows: C#, .NET, WPF, WebView2, CommunityToolkit.Mvvm, NAudio | .NET 10 | Windows desktop client |

## 19. Decisions

| Decision | Why | Cost | Revisit when |
|---|---|---|---|
| One compute plane, one database and one bucket in the EU ([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)) | AI reachable directly; one deployment and one release; one failure domain and one backup path | the database is a single source of truth: its outage stops writes | a legal requirement to keep data in another country |
| A person's zone in the cabinet; one business zone, Europe/Moscow, for the server's day and month totals ([ADR 0058](../adr/0058-time-zones-the-persons-and-the-business-zone.md)) | a person reads their own clock; the business reads its days in Moscow, and every operator sees the same day | totals no longer align with UTC days; a person's "today" and the business day differ outside Moscow's zone | the business moves its accounting to another zone |
| Directory for sign-in by HMAC(email) | one login; directory off the request path | account opening depends on the database | — |
| Transcript line: seq, durable Redis queue before display, 500-ms batches | inv-6 and nfr-9 without a DB next to the plane; ≈ 4 held connections instead of 62 | ≈ 2 ms to display; up to 1 s to the DB; Redis becomes part of capture durability | compute moves next to the Russian DB → insert before display; Redis loses data on failover more than once a quarter |
| PgBouncer and one pool per database per process | pool sum under the server limit | transaction mode forbids session-bound features (prepared statements, session locks, LISTEN) — each use must be checked | the managed database provides a built-in pooler |
| Provider port writes every cost row | inv-9; spend guards see every call | all provider clients created in one place | never |
| Shared Valkey and Qdrant in the EU | one set of services for one operator | — | — |
| WS process pool sized by configuration; 1013 when full | 2 600 concurrent meetings with Docker Compose | manual capacity; reserve idles | peak exceeds capacity more than monthly, or > 20 WS processes needed |
| Events through the outbox and TaskIQ | single-digit events per second need no extra stateful cluster | no attachment point for consumers outside the application; replay limited to 7 days | see §12 |
| Delayed actions as `errands` rows run by the scheduler | "wait, then act once" needs no extra cluster | multi-step waiting scenarios are hand-written | see §12 |
| Company = new ownership level (`org_id` + access level) | shared team space without copying data | every read path of shared domains changes | < 5% of company resources shared after six months → freeze sharing, keep seats and billing |
| One access policy, no caching of rights, RLS as second line | nfr-15, inv-14 | `SET LOCAL` per transaction; separate role for migrations and sweeps | RLS overhead > 10% of query time and isolation tests cover every read path |
| One account per person; workspaces, at launch ([ADR 0039](../adr/0039-one-account-per-person-with-workspaces.md)) | one sign-in and one Leo across Personal and workspaces, as the cabinet shows; all data of a workspace in the one database | — | — |
| Search and Leo re-check hits in the DB | index payload lags access changes | one extra DB query per search | never |
| Room transcription via LiveKit track egress | exact speaker, live transcript; a component already in the stack | egress joins the live path; one provider stream per track | egress cannot hold the needed tracks per process → revisit the track ingest path |
| Invoices matched by bank statement | legal entities pay without an acquirer | closing documents, tax, manual queue for unmatched | < 20 invoices a month → manual reconciliation |
| Audit row in the action's transaction | nfr-17, inv-17 without a separate store | one insert per admin action | never |
| Domain join + invitations; SSO and SCIM later | self-service onboarding for 5–200 seats | large customers need more | first customer with 200+ seats requires enterprise sign-in |
| Commit before response; acquirer call outside the transaction; subscription row lock | inv-3, inv-4, nfr-10 | checkout becomes two transactions with an "invoice requested" state to reconcile | never |
| CI-built images, registry, staging; production secrets closed to development | red code cannot reach production; development cannot break production | slower release; staging cost | never; staging may be stopped between releases |
| Grafana stack for observability: Prometheus, Loki, Tempo, Grafana | one ecosystem: native links metric → trace → logs; log alerts through the Loki ruler into the same Alertmanager; S3 storage available for Loki and Tempo when needed | label discipline in Loki; ad-hoc search by a high-cardinality field scans lines within the time range | ad-hoc searches by user or company over long periods become routine, or logs grow far beyond ≈ 1.5 GB/day stored → revisit the log store |
| Tempo for traces, 7 days on local storage | native Grafana integration: TraceQL, trace → logs in Loki, exemplars from Prometheus | one more store; tail sampling needed | trace volume outgrows the local disk → Tempo on S3 |
| One OpenTelemetry Collector for logs and traces | the application is independent of the stores; tail sampling in one place | one more process to run | never |
| One bucket ([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)) | one place for every object | a bucket out of reach stops file operations | — |
| Public site on Next.js, cabinet on a Vite SPA, backend only on FastAPI ([ADR 0021](../adr/0021-public-site-on-nextjs-cabinet-on-vite.md)) | public pages need server rendering and real `404` (SEO); the cabinet needs none and stays static; one API for every client | one more process role and frontend project; two translation entry points over one message format | the cabinet needs server rendering for a measured reason, or the site's server becomes a bottleneck → static generation |
| Leo conversations in the database; Valkey only for in-flight runs ([ADR 0024](../adr/0024-leo-threads-in-the-home-database.md)) | continuity across devices; Valkey is no longer the only copy | four DB transactions per turn, two in the API and two in the agent worker (agent step 17) | thread rows exceed 5 GB/month |
| One Action Gateway for every Leo write ([ADR 0025](../adr/0025-leo-action-gateway.md)) | inv-12 becomes provable: one winner, a frozen plan, idempotent execution | every write tool implements plan, preview and idempotent execute; `outcome_unknown` is a product state | the owner decides on standing approvals |
| Leo's Decision Layer on Jev with deterministic rules and fallbacks ([ADR 0026](../adr/0026-leo-decision-layer-on-jev.md)) | measurable, calibrated, cheap decisions for initiative, tool routing, memory and risk | a new external provider; an evaluation in 16 languages per policy | Jev unavailable, or worse than a policy's fallback for 4 weeks |
| Leo's initiative from events and trigger rows ([ADR 0027](../adr/0027-leo-event-driven-proactivity.md)) | load follows activity; no scans over all users | producer slices emit events | sustained > 20 events/s |
| Presigned uploads directly to the bucket; downloads streamed by the edge from presigned links (ADR 0055 point 8); lifecycle rules | no DB session or API process held by file transfer; the browser gets `nosniff` and a sandbox on every file's bytes, which a presigned link cannot add | two-step upload; abandoned uploads removed by bucket rules; download traffic crosses the plane (a Russian person's bytes travel Russia → EU → Russia) | the storage provider lacks presigned multipart or lifecycle rules, or download traffic through the plane becomes material for cost or latency |

## 20. Accepted trade-offs

- Files live in Russia while the bucket is in Timeweb `ru-1` during development (§6, ADR 0094).
- Availability = plane × database.
- A Redis failover can lose up to 1 s of transcript lines.
- 99.9% of meeting capture excludes the AI provider; its outage degrades capture.
- Double loss of a DB cluster restores in up to 4 h (beyond nfr-3).

## 21. Out of scope

- Own speech or language models in Russia.
- A second region: needs a new ADR and a data model change (ADR 0094).
- Collaboration between companies; outside a company only public links.
- Dedicated installations for companies (their cloud or servers).
- Bots that join third-party video meetings.
- Enterprise sign-in and SCIM (fr-17) — next step.
- Electronic document exchange with counterparties.
- Sharding the DB before 100 000 DAU.

## 22. Open items

| Item | Owner | Needed before |
|---|---|---|
| Legal review: personal data in the EU database (ADR 0094); files while the bucket is in Russia; telemetry without an account (ADR 0005); cross-border transfer to AI providers; processor agreement (152-FZ) and DPA (GDPR) with the list of subprocessors | owner, lawyer | first company contract |
| Tax, closing documents, document exchange for Russian legal entities | owner, accountant | first invoice |
| Jev (TypeSafe AI) as a subprocessor: within the review of AI providers above; it reads personal data under Leo's cross-border consent while its published terms stay no worse than those of Leo's models — no training, a zero-retention endpoint ([ADR 0069](../adr/0069-decision-layer-slice.md)) | owner, lawyer | the general review above; repeated if its endpoint leaves OpenRouter's zero-retention list |
| Bank for statement API | owner | first invoice |
| Provider quotas for 2 600 concurrent recognition and voice sessions | owner | 1 000 concurrent meetings |
| Seat price ≥ recognition cost ($7.92–15.84 per seat per month) plus models | owner | announcing prices |
| Measurement gates: link plane → database (latency, availability, one month); Redis latency from WS processes (< 5 ms); meetings per WS process under a real provider; tracks per egress and per WS process; RLS overhead on meeting read and search | engineering | the corresponding step |
