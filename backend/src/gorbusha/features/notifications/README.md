# Notifications

Browser Web Push subscriptions, per-person switches and the durable delivery queue.

## Public surface

- `GET /v1/notifications/settings` — whether the server is configured, the public VAPID key, the five switches and the person's active devices.
- `PATCH /v1/notifications/settings` — change any subset of `messages`, `calls`, `orders`, `support`, `announcements`; the answer is all switches as saved.
- `POST /v1/notifications/subscriptions` — upsert one browser `PushSubscription`; the endpoint is validated against known browser push services over HTTPS, credentials are sealed with the Fernet key ring and the endpoint digest is globally unique.
- `DELETE /v1/notifications/subscriptions/{subscription_id}` — remove one own device; a foreign or unknown id answers 404.
- `POST /v1/notifications/unsubscribe` — remove the own row of a browser endpoint on sign-out; idempotent.
- `POST /v1/notifications/test` — queue one localized test push for the person's active devices (5/min).
- `POST /v1/admin/notifications/broadcast` — operator broadcast to every active subscriber who allows the category, deduplicated per subscription when `dedupe_key` is given.
- `POST /v1/admin/notifications/users/{user_id}` — operator personal push. Both admin routes use the admin session cookie, same-origin policy and per-address rate limits.

## Flow

1. `infrastructure/records.py` keeps `push_subscriptions` (sealed credentials), `notification_preferences` and `push_deliveries`; all three are user-isolated by RLS. `claim_push_endpoint` is a `SECURITY DEFINER` function that releases an endpoint from its previous owner when the same browser signs in to another account. Operator routes add the `app_operator()` policy; the sweep role reads subscriptions and switches and leases deliveries.
2. `application/queue.py` writes delivery rows in the caller's transaction: personal and business-event notifications use the recipient's scope; the broadcast uses the operator session. `dedupe_key` is unique per subscription.
3. `channels/subscriptions.py` consumes `SupportReplied` (reply notice to the opener in their panel and language), `MessageSent` and `OrderStatusChanged` (fanout to the counterpart account's active people). `notifications.fanout` resolves account members in a sweep transaction and inserts per-person deliveries.
   Calls come through messaging's `call_alerts` port instead of the outbox (`application/call_push.py`, ADR 0112): `notifications.call` queues one push per device for `ringing`, `missed` and `over` under one tag, and `push_deliveries.expires_at` drops a ring that would arrive after it stopped.
4. The scheduler queues `notifications.sweep` every 2 s; it leases due rows and queues `notifications.send` on the default queue. The send task takes the row atomically under the person's scope, calls pywebpush in a worker thread with a 10 s timeout outside the transaction, then records the outcome: `sent`, `expired` (404/410 disables the subscription and drops its pending deliveries), `queued` with exponential backoff (8 attempts, 30 s doubling to 1 h) or `failed`. `notifications.purge` runs daily and removes deliveries finished more than 30 days ago and disabled subscriptions.
5. `application/account_data.py` exports the person's notification data without sealed credentials and erases subscriptions, switches and deliveries with the account.

## Settings and production gate

`.env.example` section 2 documents `NOTIFICATIONS_PUSH_ENABLED`, `NOTIFICATIONS_VAPID_PUBLIC_KEY`, `NOTIFICATIONS_VAPID_PRIVATE_KEY` and `NOTIFICATIONS_VAPID_SUBJECT`. The settings model checks the P-256 pair (both keys together, public derived from private); staging and production refuse to start with push enabled and missing keys. `deploy/staging/render-env.py` generates a pair once into `secrets/generated.env`; the owner may set their own in `.env`.

## Observability

- `gorbusha_notifications_deliveries_total{category,outcome}` — sent, retried, failed, expired.
- Structured logs carry only ids, category, attempt, HTTP status and closed error code; endpoint URLs, keys and message texts never enter logs or metrics.
- The existing queue monitors (`gorbusha_task_queue_*`, dead letters) and `/readyz` cover the background tasks; see [docs/pwa.md](../../../../../docs/pwa.md).
