/** The work tools a person may switch off in Settings › Tools. */
export const MODULES = ["meetings", "mail", "calendar", "kanban", "whiteboards", "files"] as const;
export type ModuleKey = (typeof MODULES)[number];

/** The two panels that carry the work tools; the admin panel has none. */
export type ModulePanel = "dashboard" | "store";

export type ModuleToggles = Record<ModuleKey, boolean>;

/** Каждый инструмент выключен, пока аккаунт сам его не включит (решение владельца 2026-12-21, ADR 0083). */
export const DEFAULT_MODULES: ModuleToggles = {
  meetings: false,
  mail: false,
  calendar: false,
  kanban: false,
  whiteboards: false,
  files: false,
};

/** The sidebar item that opens each module's page. */
export const MODULE_NAV_IDS: Record<ModuleKey, string> = {
  meetings: "meetings",
  mail: "mail",
  calendar: "calendar",
  kanban: "kanban",
  whiteboards: "whiteboards",
  files: "file-manager",
};

// v2: копии v1 считали отсутствующий ключ включённым и до ответа сервера показали бы старые инструменты.
const STORAGE_PREFIX = "gorbusha.modules.v2";

/** A panel's own choice: the supplier cabinet and the shop keep separate toggles. */
export const modulesStorageKey = (panel: ModulePanel): string => `${STORAGE_PREFIX}.${panel}`;

export function normalizeModules(value: unknown): ModuleToggles {
  if (typeof value !== "object" || value === null) return DEFAULT_MODULES;
  return Object.fromEntries(
    MODULES.map((key) => [key, (value as Record<string, unknown>)[key] === true]),
  ) as ModuleToggles;
}

export function parseModules(raw: string | null): ModuleToggles {
  if (raw === null) return DEFAULT_MODULES;
  try {
    return normalizeModules(JSON.parse(raw));
  } catch {
    return DEFAULT_MODULES;
  }
}

export function readModules(panel: ModulePanel): ModuleToggles {
  if (typeof window === "undefined") return DEFAULT_MODULES;
  return parseModules(window.localStorage.getItem(modulesStorageKey(panel)));
}

export function writeModules(panel: ModulePanel, modules: ModuleToggles): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(modulesStorageKey(panel), JSON.stringify(modules));
}
