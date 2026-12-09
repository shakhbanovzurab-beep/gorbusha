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

export interface RecentFlow {
  id: string;
  number: string;
  store: string;
  supplier: string;
  amount: number;
  status: string;
  createdAt: number;
}

export interface EcosystemReport {
  period: DashboardPeriod;
  since: string | null;
  stores: {
    total: number;
    active: number;
    paused: number;
    pending: number;
    newInPeriod: number;
  };
  suppliers: { total: number; verified: number };
  orders: {
    count: number;
    units: number;
    amount: number;
    statuses: StatusRow[];
    recent: RecentFlow[];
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
    plan: string | null;
    status: string;
    orders: number;
    revenue: number;
  }[];
  topSuppliers: {
    id: string;
    name: string;
    city: string;
    rating: number;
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
  recent: RecentFlow[];
  finance: FinanceFacts;
  previous: PreviousFacts;
  leo: LeoFacts;
  storage: StorageFacts;
  supplierRows: SupplierRow[];
  storeRows: StoreRow[];
  series: DashboardPoint[];
}

export interface FinanceFacts {
  gmv: number;
  orders: number;
  units: number;
  averageOrder: number;
  revenue: number;
  profit: number;
  margin: number;
  marginPercent: number | null;
  sales: number;
  averageSale: number;
  refunds: number;
  refundAmount: number;
  cancelled: number;
  cancelledAmount: number;
  cancelledShare: number | null;
  activeStores: number;
  activeSuppliers: number;
  usersTotal: number;
  usersNew: number;
  usersActive: number;
}

export interface PreviousFacts {
  gmv: number;
  orders: number;
  revenue: number;
  sales: number;
}

export interface LeoFacts {
  requests: number;
  failed: number;
  activeUsers: number;
  costUsd: number;
  costRub: number | null;
  inputTokens: number;
  outputTokens: number;
  cachedTokens: number;
  audioTokens: number;
  imageTokens: number;
}

export interface StorageFacts {
  usedBytes: number;
  files: number;
  limitBytes: number;
  over80: number;
  over90: number;
  over100: number;
}

export interface SupplierRow {
  id: string;
  name: string;
  city: string;
  status: string;
  verified: boolean;
  rating: number;
  orders: number;
  units: number;
  gmv: number;
  margin: number;
  marginPercent: number | null;
  stores: number;
  cancelled: number;
  cancelledAmount: number;
  products: number;
  inStock: number;
  lastOrder: string | null;
  lastImport: string | null;
}

export interface StoreRow {
  id: string;
  name: string;
  city: string;
  status: string;
  orders: number;
  purchases: number;
  units: number;
  averageOrder: number;
  revenue: number;
  profit: number;
  margin: number;
  marginPercent: number | null;
  sales: number;
  averageSale: number;
  refunds: number;
  refundAmount: number;
  activeProducts: number;
  lastOrder: string | null;
  lastSale: string | null;
}

export interface DashboardPoint {
  day: string;
  orders: number;
  gmv: number;
  revenue: number;
  sales: number;
  leoCostUsd: number;
  storageUsed: number;
}
