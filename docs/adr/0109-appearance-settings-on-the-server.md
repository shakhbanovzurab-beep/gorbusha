# ADR 0109 — Settings › Appearance lives on the server, streamer mode masks numbers in the cabinet

- **Status:** proposed on 2026-12-21, at the owner's request for the Appearance section.
- **Amends:** [SLICE_MAP](../plan/SLICE_MAP.md) §2.1, the row "Preferences (theme, layout, font)", which kept
  these preferences in cookies and localStorage only.
- **Context documents:** [target architecture](../design/ARCHITECTURE.md) §8 (data model) and §9 (invariants),
  [identity README](../../backend/src/gorbusha/features/identity/README.md).

## Context

The owner asked for an Appearance section in Settings for both panels, `/app` and `/store`: the interface and
code font sizes, reduced motion, separate light and dark themes, streamer mode and diff markers, saved per
person and the same in every browser and on every device. Until now the theme, palette and font lived in
cookies of one browser, so a person's choice did not follow them, and nothing hid numbers when the screen is
shown to others.

## Decision

1. **Owner: identity.** The settings are personal like the profile: table `user_appearance`, one row per
   person who changed something (absent means the defaults), each closed set and range a `CHECK`, row-level
   security of the person (`enable_user_isolation`), erased and exported with the account. Revision
   `c4e8a2f6d1b9`.
2. **API:** `GET`, `PATCH` (any subset; a theme's look by field) and `DELETE` (restore defaults)
   `/v1/me/appearance`. Every saved change raises `revision`; an unchanged request writes nothing. Writes are
   limited to 60 a minute per person.
3. **What is stored:** `interface_font_size` 12–20 (14), `code_font_size` 10–20 (12), `reduced_motion`
   `system|on|off`, `theme_mode` `light|dark|system` (light), `separate_themes`, a `light` and a `dark` look
   (`palette`, `accent`, `font` from the cabinet's own sets), `streamer_mode`, `diff_markers` `color|signs`.
   With `separate_themes` off the light look serves both themes; the palettes adapt to dark themselves.
4. **Cabinet:** the `preferences` slice owns the appearance store. The browser keeps the last answer with its
   revision (`localStorage`, one key per origin) only to draw the first frame; the server is the source of
   truth, an answer with a lower revision never replaces a newer one, and other tabs follow through the
   `storage` event. Changes show at once and are saved after 400 ms; streamer mode is saved at once. Layout
   preferences (sidebar, content width, header) stay in cookies of the browser. The former `theme_mode`,
   `theme_preset` and `font` cookies are carried to the server once for a person with no saved settings.
5. **Streamer mode** is visual privacy, not access control. Numbers in text are found by one module and
   marked through the CSS Custom Highlight API (no change to React's DOM, no shift in layout); a mutation
   observer, running only while the mode is on, marks changed nodes before the next frame, portals included.
   Charts (`data-slot="chart"`), meters, numeric fields and anything marked `data-sensitive` are blurred
   whole by CSS. Titles with digits are hidden while hovered; copied text and the copy buttons get dots for
   digits. Until the mode is known (a new browser, after sign-out) numbers stay hidden, and the panel guards
   do not render a page before the settings and the masking are ready. Without the Highlight API the working
   area is blurred whole.
6. **Budget:** the initial JS budget grows from 220 to 224 KB gzip (measured 219.4 → 222.1 KB); the sync
   engine and the masking load as separate chunks. Confirmed by the owner on 2026-12-21.
7. **Code font size, reduced motion and diff markers are not shown** (owner's decisions, 2026-12-21): the
   section offers none of them. `code_font_size`, `reduced_motion` and `diff_markers` stay in the contract and
   the table at their defaults — 12 px, `system` (motion follows the operating system) and `color` — and the
   API and the clients that send them keep working; "Restore defaults" returns a value saved earlier to its
   default. Diff markers were dropped because no screen of `/app` or `/store` shows a diff: Leo's cards carry
   only field previews, and the one diff left is the admin comparison of platform prompts.
8. **The phone's bottom bar is the person's choice** (owner's request, 2026-12-22): `phone_tabs` keeps, for the
   supplier's cabinet, the store's and the admin panel each, one to five different sections in the order shown;
   "Menu", which opens the rest, stands in the phone's header. A section is named by the last segment of its address, a closed set per panel
   (`CHECK` in the database; the domain also refuses a repeated section, `phone_tabs_malformed`). A section of a
   switched-off tool stays saved and is left out until the tool is on. Revision `b3f6a1d8e4c7` adds three columns
   whose defaults are the standard five sections. A browser cache written before the field is still valid: it reads as
   the default bar. The API must be released before the cabinet, which expects the field in the answer.

## Consequences

- A person's appearance follows them across panels, browsers and devices; a device changed elsewhere picks
  it up when the tab comes back.
- Rolling back the migration drops the table; the cabinet then keeps what it cached and shows the defaults on
  a new browser.
- Text entered into plain text fields is not masked (only numeric, date and marked fields): masking free text
  would hide names too. Screen readers read masked values only where a `SensitiveValue` marks them.
