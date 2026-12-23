import { create, type StoreApi } from "zustand";

import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { listCatalog } from "./catalog-api";

let catalogLoadId = 0;
// Тихая сверка с сервером; правка строки делает начатую сверку устаревшей, чтобы та не вернула старое значение.
let syncRun = 0;

type SetState = StoreApi<CatalogState>["setState"];

/** One load; the first answer replaces, later pages append, and a stale run is ignored. */
async function loadRows(set: SetState): Promise<void> {
  const id = ++catalogLoadId;
  let first = true;
  set({ failed: false });
  await reporting(
    set,
    () => id === catalogLoadId,
    () =>
      listCatalog(100, (page) => {
        if (id !== catalogLoadId) return;
        // Ветка первого ответа — вне state-updater: React может выполнить его позже, когда
        // `first` уже сброшен, и два ответа сложатся вдвое.
        if (first) {
          first = false;
          set({ rows: page, loaded: true });
          return;
        }
        set((state) => ({ rows: [...state.rows, ...page], loaded: true }));
      }),
  );
}

/** Runs one reading; its failure is told to the screen unless a newer reading has already begun. */
async function reporting<T>(set: SetState, current: () => boolean, read: () => Promise<T>): Promise<T> {
  try {
    return await read();
  } catch (error) {
    if (current()) set((state) => ({ failed: !state.loaded }));
    throw error;
  }
}

interface CatalogState {
  rows: CatalogRow[];
  loaded: boolean;
  /** The last reading failed and there is nothing to show yet: an empty catalogue would be a lie. */
  failed: boolean;
  load: () => Promise<void>;
  refresh: () => Promise<void>;
  /** Re-reads the catalogue in the background and swaps the rows at once, without a partial list in between. */
  sync: () => Promise<void>;
  /** The saved row; `previousKey` finds it when a rename changed the product's key. */
  updateRow: (row: CatalogRow, previousKey?: string) => void;
}

export const useCatalogStore = create<CatalogState>((set, get) => ({
  rows: [],
  loaded: false,
  failed: false,
  load: async () => {
    if (get().loaded) return;
    await loadRows(set);
  },
  refresh: async () => {
    await loadRows(set);
  },
  sync: async () => {
    const run = ++syncRun;
    const rows = await reporting(
      set,
      () => run === syncRun,
      () => listCatalog(100),
    );
    if (run === syncRun) set({ rows, loaded: true, failed: false });
  },
  updateRow: (row, previousKey) => {
    syncRun += 1;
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
