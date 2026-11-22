export type DashboardPeriod = "7d" | "30d" | "90d" | "all";

export const DASHBOARD_PERIODS: { key: DashboardPeriod; label: string }[] = [
  { key: "7d", label: "7 дней" },
  { key: "30d", label: "30 дней" },
  { key: "90d", label: "90 дней" },
  { key: "all", label: "Всё время" },
];

export interface StatusRow {
  key: string;
  label: string;
  count: number;
  amount: number;
}

export interface RecentIncoming {
  id: string;
  number: string;
  store: string;
  city: string;
  amount: number;
  status: string;
  createdAt: number;
}

export interface RecentPurchase {
  id: string;
  number: string;
  supplier: string;
  amount: number;
  status: string;
  createdAt: number;
}

export interface EcosystemReport {
  period: DashboardPeriod;
  since: number | null;
  stores: {
    total: number;
    active: number;
    paused: number;
    pending: number;
    newInPeriod: number;
    plans: { plan: string; count: number }[];
  };
  suppliers: { total: number; verified: number };
  incoming: {
    count: number;
    units: number;
    amount: number;
    statuses: StatusRow[];
    recent: RecentIncoming[];
  };
  purchases: {
    count: number;
    units: number;
    amount: number;
    statuses: StatusRow[];
    recent: RecentPurchase[];
  };
  catalog: {
    products: number;
    inStock: number;
    outOfStock: number;
    noStockData: number;
    suppliers: number;
    averagePrice: number;
    categories: { key: string; count: number }[];
  };
  topStores: {
    id: string;
    name: string;
    city: string;
    plan: string;
    status: string;
    orders: number;
    revenue: number;
  }[];
  topSuppliers: {
    id: string;
    name: string;
    city: string;
    rating: number;
    deliveryDays: number;
    products: number;
    orders: number;
    amount: number;
  }[];
  attention: {
    newIncoming: number;
    drafts: number;
    inTransit: number;
    outOfStock: number;
    pausedStores: number;
  };
}
