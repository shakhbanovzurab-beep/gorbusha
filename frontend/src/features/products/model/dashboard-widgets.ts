/** Which dashboard widgets are on; the choice survives a reload in this browser. */
export interface DashboardWidgets {
  kpis: boolean;
  employees: boolean;
  departments: boolean;
  directions: boolean;
}

export const DEFAULT_WIDGETS: DashboardWidgets = {
  kpis: true,
  employees: true,
  departments: true,
  directions: true,
};

const STORAGE_KEY = "gorbusha.dashboard.widgets.v3";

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
