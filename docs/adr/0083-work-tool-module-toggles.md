# 0083 — Work tools can be switched off per account

- **Status:** accepted by the owner on 2026-12-05; amended the same day to sync the choice
  through the account.
- **Context:** the supplier cabinet and the shop both show meetings, mail, calendar, kanban,
  whiteboards and files. A company that does not use a tool still sees its pages and pays the
  attention cost of the extra navigation. The owner wants Settings › Tools with a switch per
  module, a switched-off module to be unreachable, and the same choice on every device.

> Amended by [ADR 0125](0125-suppliers-goods-sold-on-demand.md): a store has a seventh switch, the broadcast of the
> suppliers' assortment. It opens no page, and a map saved without its key leaves it as it was.

## Decision

1. Settings › Tools shows six switches: Meetings, Mail, Calendar, Kanban, Whiteboards, Files.
2. The choice belongs to the **account**: it is stored in `organizations.tool_modules` and
   read or written through `GET/PUT /v1/account/tools`, resolved by `X-Portal-Role`. Every
   member and device of the account sees the same map; the supplier cabinet and the shop are
   separate accounts.
3. A missing key is off: every tool starts switched off until the account turns it on (owner,
   2026-12-21; until then a missing key was on). An account that saved its map keeps it. The
   browser keeps a copy for the first paint and offline use; the
   server's copy wins when it loads.
4. A switched-off tool disappears from the sidebar and the search. Every route of the module —
   including detail pages, notes under meetings and the mail inbox — redirects to the panel's
   home when opened directly.
5. The admin panel has no work tools and shows no Tools section.
6. The map holds no personal data and no secrets; it is account configuration.

## Consequences

- A JSONB column on `organizations` with a migration and one read/write route.
- The root loader reads the map before the panel renders, so a disabled route is guarded on
  the first visit, not only after the next navigation.
