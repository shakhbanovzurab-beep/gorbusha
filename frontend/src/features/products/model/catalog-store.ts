import { create } from "zustand";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { listCatalog } from "./catalog-api";

let catalogLoadId = 0;

interface CatalogState {
  rows: CatalogRow[];
  loaded: boolean;
  load: () => Promise<void>;
  refresh: () => Promise<void>;
  /** The saved row; `previousKey` finds it when a rename changed the product's key. */
  updateRow: (row: CatalogRow, previousKey?: string) => void;
}

export const useCatalogStore = create<CatalogState>((set, get) => ({
  rows: [],
  loaded: false,
  load: async () => {
    if (get().loaded) return;
    const id = ++catalogLoadId;
    let first = true;
    await listCatalog(100, (page) => {
      if (id !== catalogLoadId) return;
      set((state) => ({ rows: first ? page : [...state.rows, ...page], loaded: true }));
      first = false;
    });
  },
  refresh: async () => {
    const id = ++catalogLoadId;
    let first = true;
    await listCatalog(100, (page) => {
      if (id !== catalogLoadId) return;
      set((state) => ({ rows: first ? page : [...state.rows, ...page], loaded: true }));
      first = false;
    });
  },
  updateRow: (row, previousKey) => {
    set((state) => {
      const index = state.rows.findIndex(
        (item) => item.product.key === row.product.key || item.product.key === previousKey,
      );
      if (index < 0) return state;
      const rows = [...state.rows];
      rows[index] = row;
      return { rows };
    });
  },
}));
