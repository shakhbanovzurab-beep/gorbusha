import type { AgentDashboardAction } from "@/lib/agent-client-actions";

/** Which parts of the supplier dashboard are on; the choice survives a reload. */
export interface DashboardWidgets {
  revenue: boolean;
  orders: boolean;
  average: boolean;
  buyers: boolean;
  catalogue: boolean;
  pending: boolean;
  products: boolean;
  brands: boolean;
  stores: boolean;
}

export const DEFAULT_WIDGETS: DashboardWidgets = {
  revenue: true,
  orders: true,
  average: true,
  buyers: true,
  catalogue: true,
  pending: true,
  products: true,
  brands: true,
  stores: true,
};

const STORAGE_KEY = "gorbusha.dashboard.widgets.v5";
const KEYS = Object.keys(DEFAULT_WIDGETS) as (keyof DashboardWidgets)[];

/** The agent still names the old dashboard groups; map them to the cards they cover. */
const AGENT_KEYS: Record<string, (keyof DashboardWidgets)[]> = {
  kpis: ["revenue", "orders", "average", "buyers", "catalogue", "pending"],
  spend: ["revenue"],
  stats: ["orders", "average", "buyers"],
  top_suppliers: ["stores"],
  stores: ["stores"],
  categories: ["brands"],
  store_categories: ["brands"],
  products: ["products"],
  attention: ["pending"],
  recent: [],
};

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

/** Apply an agent's widget action to this browser's choice; the dashboard redraws. */
export function applyDashboardAction(action: AgentDashboardAction): DashboardWidgets {
  const current = loadWidgets();
  const next = { ...current };
  const chosen = new Set(action.widgets.flatMap((key) => AGENT_KEYS[key] ?? []));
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
    for (const key of KEYS) next[key] = chosen.has(key);
  }
  saveWidgets(next);
  return next;
}
