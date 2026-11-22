import { create } from "zustand";

import { type CatalogFilters, type CatalogSort, EMPTY_FILTERS } from "@/features/prices/domain/catalog-view";

export interface SavedView {
  id: string;
  name: string;
  filters: CatalogFilters;
  sort: CatalogSort;
  system: boolean;
}

const SYSTEM_VIEWS: SavedView[] = [
  { id: "view-all", name: "Все товары", filters: EMPTY_FILTERS, sort: "name", system: true },
  {
    id: "view-choice",
    name: "Есть из чего выбрать",
    filters: { ...EMPTY_FILTERS, minOffers: 2 },
    sort: "price-asc",
    system: true,
  },
  {
    id: "view-out",
    name: "Без остатка",
    filters: { ...EMPTY_FILTERS, stock: "out" },
    sort: "price-asc",
    system: true,
  },
  {
    id: "view-margin",
    name: "Самая высокая маржа",
    filters: EMPTY_FILTERS,
    sort: "margin-desc",
    system: true,
  },
];

interface ViewsState {
  views: SavedView[];
  addView: (name: string, filters: CatalogFilters, sort: CatalogSort) => void;
  removeView: (id: string) => void;
}

export const useViewsStore = create<ViewsState>((set) => ({
  views: SYSTEM_VIEWS,
  addView: (name, filters, sort) =>
    set((state) => ({
      views: [
        ...state.views,
        { id: crypto.randomUUID(), name: name.trim(), filters: structuredClone(filters), sort, system: false },
      ],
    })),
  removeView: (id) => set((state) => ({ views: state.views.filter((view) => view.system || view.id !== id) })),
}));
