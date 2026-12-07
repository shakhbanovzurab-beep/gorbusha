import type { AgentDashboardAction } from "@/lib/agent-client-actions";

/** Which cards of the shop dashboard are shown; the choice lives in this browser. */
export type StoreWidgets = {
  chart: boolean;
  kpis: boolean;
  products: boolean;
  brands: boolean;
  suppliers: boolean;
};

export const DEFAULT_STORE_WIDGETS: StoreWidgets = {
  chart: true,
  kpis: true,
  products: true,
  brands: true,
  suppliers: true,
};

const STORAGE_KEY = "gorbusha.store-dashboard.widgets.v2";
const KEYS = Object.keys(DEFAULT_STORE_WIDGETS) as (keyof StoreWidgets)[];
const AGENT_KEYS: Record<string, (keyof StoreWidgets)[]> = {
  spend: ["chart"],
  stats: ["kpis"],
  kpis: ["kpis"],
  top_suppliers: ["suppliers"],
  store_categories: ["brands"],
  products: ["products"],
  attention: ["kpis"],
  recent: ["kpis"],
};

export function loadStoreWidgets(): StoreWidgets {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_STORE_WIDGETS;
    return { ...DEFAULT_STORE_WIDGETS, ...(JSON.parse(raw) as Partial<StoreWidgets>) };
  } catch {
    return DEFAULT_STORE_WIDGETS;
  }
}

export function saveStoreWidgets(widgets: StoreWidgets) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(widgets));
  } catch {
    // Private mode and a full quota only lose the choice.
  }
}

/** Apply an agent's widget action to the shop dashboard. */
export function applyStoreDashboardAction(action: AgentDashboardAction): StoreWidgets {
  const current = loadStoreWidgets();
  const next = { ...current };
  const chosen = new Set(action.widgets.flatMap((key) => AGENT_KEYS[key] ?? []));
  for (const key of chosen) {
    if (action.action === "show") next[key] = true;
    else if (action.action === "hide") next[key] = false;
    else if (action.action === "toggle") next[key] = !next[key];
  }
  if (action.action === "only") {
    for (const key of KEYS) next[key] = chosen.has(key);
  }
  const result = action.action === "reset" ? DEFAULT_STORE_WIDGETS : next;
  saveStoreWidgets(result);
  return result;
}
