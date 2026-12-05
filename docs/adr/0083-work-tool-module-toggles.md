# 0083 — Work tools can be switched off per panel

- **Status:** accepted by the owner on 2026-12-05.
- **Context:** the supplier cabinet and the shop both show meetings, mail, calendar, kanban,
  whiteboards and files. A company that does not use a tool still sees its pages and pays the
  attention cost of the extra navigation. The owner wants Settings › Tools with a switch per
  module and wants a switched-off module to be unreachable.

## Decision

1. Settings › Tools shows six switches: Meetings, Mail, Calendar, Kanban, Whiteboards, Files.
   The supplier cabinet and the shop keep separate choices.
2. The choice is a client preference in this browser (`gorbusha.modules.v1.<panel>`), shared
   by the settings dialog, the sidebar and the route guards.
3. A switched-off tool disappears from the sidebar. Every route of the module — including its
   detail pages, notes under meetings and the mail inbox — redirects to the panel's home when
   opened directly. Switching the tool on restores the routes at once.
4. The admin panel has no work tools and shows no Tools section.
5. The setting is not account data: it changes no server state and is not part of export or
   erasure.

## Consequences

- A new settings section and a small external store; no API or migration.
- Route loaders check the same value as the sidebar, so a hidden page cannot be opened by
  typing its address.
