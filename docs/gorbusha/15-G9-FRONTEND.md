# G9 — Frontend adaptation release

**Goal:** no shipped slice reads a mock; the contract changes of G0-G8 are in the cabinet;
orphaned screens are gone; the gates are green and the production build contains no mocks.

## Delivered

1. **Shipped slices read their APIs.** Account/team, catalog, orders, sales, messaging, API
   access, analytics, support and calendar already used their routes; G9 removes the mock
   handlers that were still registered beside them for identity, file manager, meetings,
   studio, admin users, admin AI models, admin LiveKit and admin platform prompts.
2. **Orphaned screens deleted.** Hubs, knowledge base, productivity, desktop download,
   mail/inbox (both panels), the standalone chats OAuth branch and the standalone Studio
   page are removed together with their routes and feature folders. `notes` stays and its
   detail route is mounted; meetings stay account-only, without workspace sharing cards.
3. **Leo's page list matches the router.** `/app/inbox`, `/app/mail` and the orphaned pages
   are gone from `cabinet_pages`; notes and calendar remain. The router/Leo test is green.
4. **Workspace sharing UI on file manager stays dormant.** File-manager still renders the
   retained workspace widgets, but the file-manager mocks are deleted; the production build
   contains no mock. Removing the sharing widget itself belongs to the account-board
   follow-up in G8.
5. **Unserved-slices list is empty.** `isServed` now keeps every remaining slice; its test
   checks that notes and calendar are served in API mode.
6. **Docs and i18n sources updated.** Deleted slices are removed from `LOCALIZED_SOURCES`;
   the G8 cleanup and this G9 pass are recorded in the package docs.

## Gates

- `npm run typecheck` — pass.
- `npm test` — 153 files, **513 tests** pass (the deleted orphan tests went with their
  slices).
- `npm run build` — pass, `dist` reports **no mocks**.
- `npm run doctor` — **100 / 100**.
- Architecture, import rules, i18n and Leo page gates pass.

## Remaining mocks

Mocks still registered are for slices whose admin/payment API is not published yet:
admin apps/releases, admin billing, admin errors, admin plans/promo codes, the payment
checkout/sales-inquiry part of upgrade, and the retained workspace/chats development
widgets that are not routed. They are development-only; the production build strips them.
`dev:api` covers every routed screen of the shipped slices.

## Deferred

- Account boards/rooms and Leo's account toolset (G8.2, G8.3, G8.7).
- Unified Gorbusha plan catalogue and admin finance/billing API (G8.8).
- Connector screen/provider flows (G8.9, GB-D11).
