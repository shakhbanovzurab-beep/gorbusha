/**
 * Settings API contract for the preferences other slices still own (hotkeys), served under
 * `/api/settings` by the development mocks until their owners publish routes. snake_case to match Pydantic.
 * See docs/settings-api.md. The account, avatar, consents, devices, export and deletion belong to identity
 * (`/v1/me*`). Billing and usage, MCP, memory and connectors have their own contract files beside this one.
 */

import type { HotkeyBindings } from "./hotkeys";

/* ---------- Preferences: GET /settings, PATCH /settings (any subset) ---------- */

/** How much Leo says by default, in the order the picker shows them. */
export const RESPONSE_LENGTHS = ["concise", "balanced", "detailed"] as const;
export type ResponseLength = (typeof RESPONSE_LENGTHS)[number];

/**
 * The preferences still served by mocks: capture's hotkeys. Settings › Leo is agent's (`/v1/agent/settings`,
 * see docs/leo-api.md), memory's switch is memory's (`/v1/agent/memory/settings`, see docs/memory-api.md);
 * `RESPONSE_LENGTHS` names Leo's length options in order.
 */
export type UserSettings = {
  /* Hotkeys */
  /**
   * The desktop app's global shortcuts the user changed (see domain/hotkeys.ts): a combo such as
   * "Mod+Alt+Z", or null for "off". A PATCH replaces the whole map; an id left out uses its default.
   */
  hotkeys: HotkeyBindings;
};

export type SettingsPatch = Partial<UserSettings>;

/* ---------- Avatar: prepared here, saved through identity's PUT /v1/me/avatar ---------- */

/** The browser crops to a square and scales to this many pixels a side before uploading. */
export const AVATAR_SIZE = 256;
/** Largest upload the server accepts, after the browser has scaled it. */
export const AVATAR_MAX_BYTES = 1024 * 1024;
export const AVATAR_TYPES = ["image/webp", "image/jpeg", "image/png"] as const;

export const NAME_MAX = 80;
