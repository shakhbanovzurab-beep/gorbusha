/** The work tools a person may switch off in Settings › Tools. */
export const MODULES = ["meetings", "mail", "calendar", "kanban", "whiteboards", "files"] as const;
export type ModuleKey = (typeof MODULES)[number];

/** The two panels that carry the work tools; the admin panel has none. */
export type ModulePanel = "dashboard" | "store";

export type ModuleToggles = Record<ModuleKey, boolean>;

export const ALL_MODULES_ENABLED: ModuleToggles = {
  meetings: true,
  mail: true,
  calendar: true,
  kanban: true,
  whiteboards: true,
  files: true,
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

const STORAGE_PREFIX = "gorbusha.modules.v1";

/** A panel's own choice: the supplier cabinet and the shop keep separate toggles. */
export const modulesStorageKey = (panel: ModulePanel): string => `${STORAGE_PREFIX}.${panel}`;

export function normalizeModules(value: unknown): ModuleToggles {
  if (typeof value !== "object" || value === null) return ALL_MODULES_ENABLED;
  return Object.fromEntries(
    MODULES.map((key) => [key, (value as Record<string, unknown>)[key] !== false]),
  ) as ModuleToggles;
}

export function parseModules(raw: string | null): ModuleToggles {
  if (raw === null) return ALL_MODULES_ENABLED;
  try {
    return normalizeModules(JSON.parse(raw));
  } catch {
    return ALL_MODULES_ENABLED;
  }
}

export function readModules(panel: ModulePanel): ModuleToggles {
  if (typeof window === "undefined") return ALL_MODULES_ENABLED;
  return parseModules(window.localStorage.getItem(modulesStorageKey(panel)));
}

export function writeModules(panel: ModulePanel, modules: ModuleToggles): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(modulesStorageKey(panel), JSON.stringify(modules));
}
