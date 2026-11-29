import type { AgentDashboardAction } from "@/lib/agent-client-actions";

/** Which dashboard widgets are on; the choice survives a reload in this browser. */
export interface DashboardWidgets {
  kpis: boolean;
  stores: boolean;
  categories: boolean;
  products: boolean;
}

export const DEFAULT_WIDGETS: DashboardWidgets = {
  kpis: true,
  stores: true,
  categories: true,
  products: true,
};

const STORAGE_KEY = "gorbusha.dashboard.widgets.v4";

export function loadWidgets(): DashboardWidgets {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_WIDGETS;
    return { ...DEFAULT_WIDGETS, ...(JSON.parse(raw) as Partial<DashboardWidgets>) };
  } catch {
    return DEFAULT_WIDGETS;
  }
}

export function saveWidgets(widgets: DashboardWidgets) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(widgets));
  } catch {
    // Private mode and a full quota only lose the choice, not the dashboard.
  }
}


type SupplierWidgetKey = "kpis" | "stores" | "categories" | "products";
const KEYS: readonly SupplierWidgetKey[] = ["kpis", "stores", "categories", "products"];

/** Apply an agent's widget action to this browser's choice; the dashboard redraws. */
export function applyDashboardAction(action: AgentDashboardAction): DashboardWidgets {
  const current = loadWidgets();
  const next = { ...current };
  const chosen = action.widgets.filter((key): key is SupplierWidgetKey =>
    (KEYS as readonly string[]).includes(key),
  );
  if (action.action === "reset") {
    saveWidgets(DEFAULT_WIDGETS);
    return DEFAULT_WIDGETS;
  }
  for (const key of chosen) {
    if (action.action === "show") next[key] = true;
    else if (action.action === "hide") next[key] = false;
    else if (action.action === "toggle") next[key] = !next[key];
  }
  if (action.action === "only") {
    for (const key of KEYS) next[key] = chosen.includes(key);
  }
  saveWidgets(next);
  return next;
}
