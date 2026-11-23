import { create } from "zustand";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { listCatalog } from "./catalog-api";

interface CatalogState {
  rows: CatalogRow[];
  loaded: boolean;
  load: () => Promise<void>;
  refresh: () => Promise<void>;
  updateRow: (row: CatalogRow) => void;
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
  updateRow: (row) => {
    set((state) => ({
      rows: state.rows.map((item) => (item.product.key === row.product.key ? row : item)),
    }));
  },
}));
