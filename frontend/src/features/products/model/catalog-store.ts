import { create } from "zustand";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { listCatalog } from "./catalog-api";

interface CatalogState {
  rows: CatalogRow[];
  loaded: boolean;
  load: () => Promise<void>;
  refresh: () => Promise<void>;
  /** The saved row; `previousKey` finds it when a rename changed the product's key. */
  updateRow: (row: CatalogRow, previousKey?: string) => void;
}

export const useCatalogStore = create<CatalogState>((set) => ({
  rows: [],
  loaded: false,
  load: async () => {
    const rows = await listCatalog();
    set({ rows, loaded: true });
  },
  refresh: async () => {
    const rows = await listCatalog();
    set({ rows });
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
