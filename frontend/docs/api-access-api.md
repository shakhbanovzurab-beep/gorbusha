# API access settings

Settings › API calls `/v1/api-access/{account}/*` with the signed-in session. The path
account (`supplier` or `store`) is a role hint; the server resolves the real membership and
requires the `team` permission, so it is never a grant.

`api/mappers.ts` converts the backend's snake_case rows to the screen's camelCase contract:
keys (secret only on create), the 24-hour overview, the request journal, webhook endpoints
and deliveries, Telegram and the playground result. `api/telegram-api.ts` holds the bot and
playground calls; the rest is in `api-access-api.ts`. The feature has no mock handlers.

The screen's playground runs a safe GET with the chosen key and writes the same request log
as an external call. Keys, webhooks and the bot are managed by the same settings dialog for
both panels.

The Telegram tab also opens the public showcase (`/v1/shop-bot`): enable it, set its title,
description, manager chat, contact phone and payment/delivery terms. Buyers get smart search
and an AI assistant over the account's goods; the manager handles requests in Telegram. The
«Заявки» tab was removed from the cabinet by the owner's decision on 2026-12-02. See
[ADR 0081](../../docs/adr/0081-telegram-shop-bot.md).
