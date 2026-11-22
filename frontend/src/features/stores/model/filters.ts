import type { Store, StoreStatus } from "../domain/store";

export interface StoreFilters {
  query: string;
  status: "all" | StoreStatus;
  city: string | null;
}

export const EMPTY_STORE_FILTERS: StoreFilters = { query: "", status: "all", city: null };

const matches = (store: Store, query: string) => {
  if (!query) return true;
  const haystack = [store.name, store.city, store.contact, store.email, store.phone, store.profile]
    .join(" ")
    .toLowerCase();
  return haystack.includes(query.toLowerCase());
};

/** The table's shops: search over the visible fields, then the status and city filters. */
export function filterStores(stores: Store[], filters: StoreFilters): Store[] {
  return stores.filter(
    (store) =>
      matches(store, filters.query.trim()) &&
      (filters.status === "all" || store.status === filters.status) &&
      (filters.city === null || store.city === filters.city),
  );
}

export interface StoreTotals {
  total: number;
  active: number;
  pending: number;
  paused: number;
  revenue: number;
}

/** The counters for the dashboard cards and the status filter. */
export function storeTotals(stores: Store[]): StoreTotals {
  let active = 0;
  let pending = 0;
  let paused = 0;
  let revenue = 0;
  for (const store of stores) {
    if (store.status === "active") active += 1;
    else if (store.status === "pending") pending += 1;
    else paused += 1;
    revenue += store.revenue;
  }
  return { total: stores.length, active, pending, paused, revenue };
}
