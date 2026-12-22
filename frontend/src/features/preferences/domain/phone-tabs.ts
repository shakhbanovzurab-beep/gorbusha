import type { components } from "@/lib/api/generated/schema";

// Относительный путь: домен читает и сборка (boot-скрипт), где алиаса @ ещё нет.
import type { Panel } from "../../../lib/panel";

/** The phone's bottom bar of every panel: sections by the last segment of their address, in the order shown. */
export type PhoneTabs = components["schemas"]["PhoneTabsOut"];
export type PhoneTabsPatch = components["schemas"]["PhoneTabsPatch"];

export const PHONE_TABS_MAX = 5;

const TOOLS = ["meetings", "mail", "calendar", "kanban", "whiteboards", "file-manager"] as const;

export const SUPPLIER_SECTIONS = ["dashboard", "products", "stores", "orders", "messages", ...TOOLS] as const;
export const STORE_SECTIONS = [
  "dashboard",
  "products",
  "orders",
  "my-products",
  "sales",
  "suppliers",
  "messages",
  ...TOOLS,
] as const;
export const ADMIN_SECTIONS = ["dashboard", "users", "plans", "ai-models", "livekit", "support", "complaints"] as const;

export const PHONE_TABS_DEFAULT: PhoneTabs = {
  supplier: ["dashboard", "products", "stores", "orders", "messages"],
  store: ["dashboard", "products", "orders", "sales", "messages"],
  admin: ["dashboard", "users", "ai-models", "support", "complaints"],
};

/** Имя панели в контракте: личный кабинет — это кабинет поставщика. */
const PANEL_KEYS = { dashboard: "supplier", store: "store", admin: "admin" } as const satisfies Record<
  Panel,
  keyof PhoneTabs
>;

function known<T extends string>(sections: readonly T[], values: readonly unknown[]): T[] {
  const names = new Set<unknown>(sections);
  return values.filter((value): value is T => names.has(value));
}

export const tabsOf = (tabs: PhoneTabs, panel: Panel): readonly string[] => tabs[PANEL_KEYS[panel]];

/** Изменение нижней панели одного кабинета; панели остальных не затрагиваются. */
export function tabsPatch(panel: Panel, sections: readonly string[]): PhoneTabsPatch {
  if (panel === "store") return { store: known(STORE_SECTIONS, sections) };
  return panel === "admin"
    ? { admin: known(ADMIN_SECTIONS, sections) }
    : { supplier: known(SUPPLIER_SECTIONS, sections) };
}

export function mergeTabs(tabs: PhoneTabs, patch: PhoneTabsPatch | null | undefined): PhoneTabs {
  if (!patch) return tabs;
  return {
    supplier: patch.supplier ?? tabs.supplier,
    store: patch.store ?? tabs.store,
    admin: patch.admin ?? tabs.admin,
  };
}

function barOf<T extends string>(sections: readonly T[], value: unknown, fallback: T[]): T[] {
  if (!Array.isArray(value) || value.length < 1 || value.length > PHONE_TABS_MAX) return fallback;
  const bar = known(sections, value);
  return bar.length === value.length && new Set(bar).size === bar.length ? bar : fallback;
}

/**
 * Нижняя панель из кеша браузера. Кеш, записанный до её появления или версией с другими разделами, остальные
 * настройки не портит: до ответа сервера показывается обычный набор.
 */
export function parsePhoneTabs(value: unknown): PhoneTabs {
  const tabs = typeof value === "object" && value !== null ? (value as Record<string, unknown>) : {};
  return {
    supplier: barOf(SUPPLIER_SECTIONS, tabs.supplier, PHONE_TABS_DEFAULT.supplier),
    store: barOf(STORE_SECTIONS, tabs.store, PHONE_TABS_DEFAULT.store),
    admin: barOf(ADMIN_SECTIONS, tabs.admin, PHONE_TABS_DEFAULT.admin),
  };
}

/**
 * Ставит раздел на место `slot` среди показанных. Раздел, который уже стоит на другом месте, меняется с прежним
 * местами; свободное место заполняется в конец. Сохранённый раздел выключенного инструмента не показан, но
 * остаётся в наборе, пока его место не понадобится.
 */
export function placeSection(
  saved: readonly string[],
  shown: readonly string[],
  slot: number,
  section: string,
): string[] {
  const current = shown[slot];
  if (current !== undefined) {
    return saved.map((item) => {
      if (item === current) return section;
      return item === section ? current : item;
    });
  }
  const visible = new Set(shown);
  const spare = saved.length < PHONE_TABS_MAX ? undefined : saved.find((item) => !visible.has(item));
  return [...saved.filter((item) => item !== spare && item !== section), section];
}
