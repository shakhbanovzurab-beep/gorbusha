# PWA, offline mode and Web Push

The cabinet is an installable Progressive Web App with Web Push notifications. This
document covers the architecture, configuration, deployment and operation. The backend
slice is [`features/notifications`](../backend/src/gorbusha/features/notifications/README.md);
the decision record is [ADR 0107](adr/0107-pwa-and-web-push-notifications.md).

## What ships

- **Manifest and icons** — `/app/manifest.webmanifest` with `display: standalone`, scope `/`,
  start URL `/app/dashboard`, 192/512 icons, a maskable 512 icon, shortcuts, iOS meta tags,
  Apple touch icon and launch splashes for every current iPhone and iPad size. iOS loads a splash once, at
  installation, so splashes are not precached. The manifest is served with `application/manifest+json`.
- **Service worker** — `src/pwa/service-worker.js` is bundled by Rollup/Workbox at build time
  into `dist/sw.js` (`tooling/pwa.ts`). It is an IIFE, registered from `/app/sw.js` with
  `scope: "/"` and the edge answers it with `Service-Worker-Allowed: /` and `no-cache`.
  - **Precache** (Workbox `precacheAndRoute`): app shell, offline page, manifest, icons and
    entry assets; `cleanupOutdatedCaches` removes old precache versions.
  - **Hashed assets** (`/app/assets/*`, `/app/wb/*`): `CacheFirst` with a 400-entry, 30-day
    `ExpirationPlugin`.
  - **Private paths** (`/v1/*`, `/api/*`, `/dl/*`, `/rtc/*`): `NetworkOnly`; they are never
    stored in Cache Storage, so logout and account switches cannot expose stale private data.
  - **Navigations**: network first (4.5 s timeout); when the network fails the precached
    `/app/offline.html` is shown. That page is localized in Russian/English and reloads itself
    when the browser comes back online.
  - **Updates**: the worker never calls `skipWaiting` itself. The app detects a waiting worker
    (`pwa-store.ts`) and offers an «Update» toast; pressing it posts `SKIP_WAITING`, and the
    page reloads once on `controllerchange`. Forms and in-memory state are not replaced under
    the person.
  - **Push handlers** (`sw-push.js`): JSON payload validation, `showNotification` when no
    visible tab exists, focus/navigate on click (only same-origin cabinet paths), and
    `pushsubscriptionchange` resubscription notifying open tabs.
- **Install UI** — `PwaInstallBanner` in the panel shows Chrome/Edge's install prompt when
  `beforeinstallprompt` fires and iOS «Share → Add to Home Screen» instructions on iPhone/iPad;
  it hides after install or dismissal (`localStorage` key `gorbusha:pwa-install-dismissed`).
- **Settings › Notifications** — push status (unsupported, unconfigured, denied, available,
  subscribed, loading and error states), explicit Enable button (the only place
  `Notification.requestPermission()` is called), Send test, Turn off, five preference switches
  (`messages`, `calls`, `orders`, `support`, `announcements`) and the list of registered devices.
- **Sign-out** — before ending the session the app removes the browser subscription from the
  server and calls `PushSubscription.unsubscribe()`; the server also drops an endpoint from its
  previous owner when another account registers it, and expired endpoints (HTTP 404/410) are
  disabled on send.

## Calls

A call of the messenger reaches devices with no cabinet open ([ADR 0112](adr/0112-messenger-sync-delivery-and-server-owned-calls.md)).
The push carries the call's id, phase and the time the ringing stops:

- `ringing` — a card that stays, with «Answer» and «Decline». A cabinet that is open and connected
  rings itself and the card is not shown.
- `missed` replaces the card; a ring that arrives late is shown as missed at once.
- `over` removes the card: the call was answered or declined on another device.

Pressing the card or «Answer» opens the conversation with the ringing call. «Decline» is carried
out by an open window; without one the cabinet opens and declines.

What platforms allow:

| Platform | A call with the cabinet closed |
|---|---|
| Android, desktop Chrome and Edge | Card with buttons and vibration (Android); it stays until answered |
| iPhone and iPad | Only a cabinet installed on the Home Screen, iOS 16.4 or later. One notification with the system sound: no buttons, no repeated ring, no full-screen call |
| Firefox, Safari on Mac | A notification; buttons depend on the browser |

A web application cannot ring like a phone (CallKit, full-screen intents); that needs a native
client. The system may delay a push in battery saving, so a call is also kept in the thread as missed.

## Configuration

Section 2 of [`.env.example`](../.env.example):

| Variable | Purpose |
|---|---|
| `NOTIFICATIONS_PUSH_ENABLED` | Master switch; default `true`. With `false` the UI says push is unavailable and the gate does not require keys. |
| `NOTIFICATIONS_VAPID_PUBLIC_KEY` | Public VAPID key (base64url, 65-byte uncompressed P-256 point); sent to the browser. |
| `NOTIFICATIONS_VAPID_PRIVATE_KEY` | Private VAPID key (base64url, 32 bytes); secret, server-only. Both keys must match and come together. |
| `NOTIFICATIONS_VAPID_SUBJECT` | VAPID subject claim: `mailto:support@gorbusha.tech` or an HTTPS URL. |
| `FERNET_KEY` | Existing platform key ring; seals subscription endpoints, `p256dh` and `auth` at rest (already required outside development). |

Generate a pair for local development:

```bash
cd backend
uv run python - <<'PY'
import base64
from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid

v = Vapid()
v.generate_keys()
private = v.private_key.private_numbers().private_value.to_bytes(32, "big")
public = v.public_key.public_bytes(
    serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
)
encode = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
print("NOTIFICATIONS_VAPID_PRIVATE_KEY=" + encode(private))
print("NOTIFICATIONS_VAPID_PUBLIC_KEY=" + encode(public))
PY
```

On staging/production `deploy/staging/render-env.py` creates a pair once into
`secrets/generated.env` (reused on every render) and writes it to `.env.staging`; keys set in
the owner's `.env` take priority. The production gate refuses to start with push enabled and
missing keys. HTTPS (or localhost during development) is required by browsers for service
workers and Push API.

## Runtime and operations

- **API**: see the slice [README](../backend/src/gorbusha/features/notifications/README.md).
  The browser receives only metadata and the VAPID public key; endpoint URLs and keys stay in
  the database encrypted. Registration is rate-limited per person and per address, test pushes
  at 5/min per person, admin broadcasts at 10/min per address.
- **Security**: endpoints must be HTTPS URLs of known browser push services (FCM, Mozilla,
  Apple, WNS); arbitrary URLs are refused (SSRF protection). Notification targets must be
  internal `/app`, `/store` or `/admin` paths without traversal or fragments, validated on the
  server, in the browser runtime and again in the service worker. Admin routes use the
  `gorbusha_admin` HttpOnly SameSite=Strict cookie scoped to `/v1/admin`. Payloads are bounded
  (80/500/512 characters, 3.5 KB encoded); subscription and delivery rows are protected by
  row-level security and included in account export/erasure.
- **Delivery**: `notifications.sweep` runs every 2 s, queues `notifications.send`; send calls
  pywebpush in a worker thread with a 10 s timeout outside database transactions. Retries use
  the row: 8 attempts, 30 s exponential backoff up to 1 h; 404/410 disables the subscription
  and drops pending deliveries; delivery rows finished over 30 days ago are purged daily.
  `dedupe_key` prevents duplicate rows per subscription; event consumers are idempotent by
  event id; tasks tolerate redelivery.
- **Logs and metrics**: `gorbusha_notifications_deliveries_total{category,outcome}` (sent,
  retried, failed, expired) plus structured lines with ids, category, attempt and HTTP status;
  endpoint URLs, keys, titles and bodies are never logged. Queue depths, retries and dead
  letters are covered by the existing task dashboards/alerts; every role reports `/livez`,
  `/readyz` and `/metrics`. Search logs for «Push-уведомление не доставлено»,
  «Подписка push устарела и отключена» and «Массовая рассылка push поставлена».
- **Troubleshooting**:
  - UI says unavailable — server has push disabled or keys missing; check `/v1/notifications/settings` `push_enabled`/`vapid_public_key` and the start gate.
  - Permission denied — the person must allow notifications in browser site settings; the app never re-prompts automatically.
  - Subscriptions disappear — 404/410 from FCM/Apple/Mozilla disables them; the browser gets a new subscription on next Enable, and `pushsubscriptionchange` resyncs open tabs.
  - Broadcast queued 0 — check the category switch (`announcements` by default) or `dedupe_key` already used.
  - Test notification not shown — allow notifications first, ensure at least one device is listed; the test is delivered asynchronously by the sweep.

## Development, tests and release

- `npm run dev` keeps MSW mocks; notifications API is mocked in `features/notifications/mocks`. PWA service worker is registered only in production builds (`import.meta.env.PROD`).
- Checks: frontend `npm run typecheck`, `npm test`, `npm run build` (checks `sw.js` and budgets), `npm run i18n:check`, `npm run doctor -- --score`; backend `uv run pytest tests/features/notifications tests/composition/test_public_routes.py tests/composition/test_account_data.py`, `uv run lint-imports`, `uv run mypy .`, `uv run python-doctor . --score`; repository `python3 scripts/ci/check_repository.py`, `python3 scripts/ci/check_secrets.py`.
- E2E PWA smoke (needs a prior `npm run build`): `npm run test:e2e:pwa` starts `vite preview` in Chromium, checks manifest, SW scope/control, precache, offline fallback and automatic return online, and verifies private API paths never enter Cache Storage.
- Release: the edge image serves `/app/sw.js` through the dedicated Nginx location with `Service-Worker-Allowed: /` and no-cache; the backend image runs migration `9e8d7c6b5a4f` (tables, RLS, operator/sweeper policies, `claim_push_endpoint`) before `api`/workers/scheduler start. `render-env.py` adds the VAPID pair; no manual SQL is needed. Rollback of the backend image leaves the expand-only tables in place; the previous edge serves the old static cabinet.
