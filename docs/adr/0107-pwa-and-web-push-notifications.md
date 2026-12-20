# ADR 0107 — Installable PWA, offline fallback and Web Push notifications

- **Status:** accepted
- **Date:** 2026-12-20
- **Context:** the cabinet is a Vite SPA under `/app/`, `/store/` and `/admin/` served by the
  edge; users need an installable app with push notifications, offline handling and no
  leakage of private API data across logout or account switches.

## Decisions

1. **Manifest and installability.** `/app/manifest.webmanifest` declares `id: /app/`,
   `start_url: /app/dashboard`, `scope: /`, `display: standalone`, 192/512/maskable icons,
   SVG icon and app shortcuts. iOS gets meta tags, a 180px touch icon and launch splash
   images. The install banner uses `beforeinstallprompt` where available and «Share → Add to
   Home Screen» instructions on iOS; it is dismissible and hidden when already installed.
2. **Service worker build and scope.** `src/pwa/service-worker.js` imports Workbox
   (`workbox-precaching`, `workbox-routing`, `workbox-strategies`, `workbox-expiration`) and
   is bundled as a single IIFE by Rollup during `vite build` (`tooling/pwa.ts`). It is
   served at `/app/sw.js` with `Service-Worker-Allowed: /` and `no-cache`, so one worker
   controls every cabinet path. Precache contains the shell, offline page, manifest, icons
   and entry assets; hashed assets use `CacheFirst` with a bounded `ExpirationPlugin`;
   `/v1/*`, `/api/*`, `/dl/*` and `/rtc/*` are `NetworkOnly` and never enter Cache Storage.
   Navigation requests are network-first with a 4.5 s timeout and fall back to a static,
   localized `/app/offline.html` that reloads itself when the browser is online again.
3. **Safe updates.** The worker never calls `skipWaiting` on install. The client detects a
   waiting worker, offers an explicit «Update» action and posts `SKIP_WAITING`; the page
   reloads once on `controllerchange`, so user data and forms are not replaced underfoot.
   The build injects a content-hashed Workbox precache manifest and removes old precaches.
4. **Push subscriptions and security.** A new backend slice `notifications` owns
   `push_subscriptions`, `notification_preferences` and `push_deliveries` with user-level
   RLS. Subscription endpoints are restricted to HTTPS URLs of known browser push services
   (SSRF protection); `p256dh`/`auth` and the endpoint are sealed with the existing Fernet
   key ring. A `SECURITY DEFINER` function releases an endpoint from its previous owner
   when the same browser signs in to another account; sign-out unregisters the endpoint and
   unsubscribes the browser. Operator policies (`app_operator()`) allow personal and mass
   sends only through the admin’s HttpOnly SameSite=Strict cookie, with rate limits.
5. **VAPID configuration.** `NOTIFICATIONS_VAPID_PUBLIC_KEY`,
   `NOTIFICATIONS_VAPID_PRIVATE_KEY`, `NOTIFICATIONS_VAPID_SUBJECT` and
   `NOTIFICATIONS_PUSH_ENABLED` live in environment variables and are documented in
   `.env.example`; the settings validator checks that the pair is a matching P-256 pair and
   the production gate refuses to start with push enabled and no keys.
   `deploy/staging/render-env.py` generates a pair once into `secrets/generated.env`; owner
   values win. The private key never reaches logs, metrics, API responses or the database.
6. **Delivery.** Notifications are written as durable rows in the caller’s transaction.
   `notifications.sweep` (every 2 s) leases due rows to `notifications.send` on the default
   queue; the task calls pywebpush in a worker thread with a 10 s timeout outside any
   transaction, then records sent, expired (404/410 disables the subscription and drops its
   pending deliveries), retried with exponential backoff (8 attempts up to an hour) or
   failed. `dedupe_key` is unique per subscription; `notifications.purge` removes finished
   deliveries and disabled subscriptions after 30 days. Events (`SupportReplied`,
   `MessageSent`, `OrderStatusChanged`) feed personal/fanout notifications; admin routes
   send personal pushes and category-opt-in broadcasts.
7. **Preferences and data rights.** The person has four switches (`messages`, `orders`,
   `support`, `announcements`) and may remove devices. The slice registers its tables in the
   account export/erasure registry: export omits sealed credentials and erasure removes all
   notifications rows. The Settings › Notifications UI exposes loading, unsupported,
   unconfigured, denied, available, subscribed and error states; `Notification.requestPermission`
   is called only after pressing Enable.

## Consequences

- The edge must keep `/app/sw.js` unbuffered/uncached with `Service-Worker-Allowed: /`;
  plain `application/javascript` is enough and CSP `worker-src 'self'` already permits it.
- Browser push providers require HTTPS; local development works on `localhost` with keys
  from `.env`, while staging/production get generated keys through `render-env.py`.
- The migration `9e8d7c6b5a4f` is expand-only and reversible; previous backend images start
  against it, and the previous edge serves the old static cabinet without the worker.
- Observability uses `gorbusha_notifications_deliveries_total{category,outcome}` and
  structured logs with ids only; queue health, retries and dead letters stay on the shared
  task monitors.
