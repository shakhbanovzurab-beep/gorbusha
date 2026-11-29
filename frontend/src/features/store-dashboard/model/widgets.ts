import type { AgentDashboardAction, DashboardWidgetKey } from "@/lib/agent-client-actions";

/** Which cards of the shop dashboard are shown; the choice lives in this browser. */
export type StoreWidgets = {
  spend: boolean;
  stats: boolean;
  top_suppliers: boolean;
  store_categories: boolean;
  attention: boolean;
  recent: boolean;
};

export const DEFAULT_STORE_WIDGETS: StoreWidgets = {
  spend: true,
  stats: true,
  top_suppliers: true,
  store_categories: true,
  attention: true,
  recent: true,
};

const STORAGE_KEY = "gorbusha.store-dashboard.widgets.v1";
const KEYS: readonly DashboardWidgetKey[] = [
  "spend",
  "stats",
  "top_suppliers",
  "store_categories",
  "attention",
  "recent",
];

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
  const chosen = action.widgets.filter((key): key is keyof StoreWidgets => KEYS.includes(key));
  for (const key of chosen) {
    if (action.action === "show") next[key] = true;
    else if (action.action === "hide") next[key] = false;
    else if (action.action === "toggle") next[key] = !next[key];
  }
  if (action.action === "only") {
    for (const key of KEYS as readonly (keyof StoreWidgets)[]) next[key] = chosen.includes(key);
  }
  const result = action.action === "reset" ? DEFAULT_STORE_WIDGETS : next;
  saveStoreWidgets(result);
  return result;
}
