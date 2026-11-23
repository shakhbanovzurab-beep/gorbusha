import { create } from "zustand";

import { ApiError } from "@/lib/api/errors";

import {
  createPriceList,
  createVendor,
  deletePriceList,
  listPriceLists,
  listVendors,
  readPriceList,
  replacePriceList,
  uploadPriceList,
} from "../api/prices-api";
import type { ImportEntry, PriceList, PriceProduct, Supplier } from "../domain/contracts";

interface PricesState {
  suppliers: Supplier[];
  priceLists: PriceList[];
  /** Products of every price list, by list id; the catalogue reads the API in G1.8b. */
  products: Record<string, PriceProduct[]>;
  load: () => Promise<void>;
  addSupplier: (name: string) => Promise<Supplier>;
  importFiles: (entries: ImportEntry[]) => Promise<void>;
  replaceFile: (id: string, file: File) => Promise<void>;
  removePriceList: (id: string) => Promise<void>;
}

const POLL_INTERVAL_MS = 1200;
const POLL_ATTEMPTS = 50;

const wait = () => new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS));

export const usePricesStore = create<PricesState>((set, get) => ({
  suppliers: [],
  priceLists: [],
  products: {},

  load: async () => {
    const [suppliers, priceLists] = await Promise.all([listVendors(), listPriceLists()]);
    set({ suppliers, priceLists });
  },

  addSupplier: async (name) => {
    const clean = name.split(/\s+/).filter(Boolean).join(" ");
    const key = clean.toLocaleLowerCase();
    const existing = get().suppliers.find(
      (supplier) => supplier.name.split(/\s+/).filter(Boolean).join(" ").toLocaleLowerCase() === key,
    );
    if (existing) return existing;
    try {
      const supplier = await createVendor(clean);
      set((state) => ({ suppliers: [...state.suppliers, supplier] }));
      return supplier;
    } catch (error) {
      if (!(error instanceof ApiError) || error.code !== "vendor_exists") throw error;
      const suppliers = await listVendors();
      set({ suppliers });
      const found = suppliers.find(
        (supplier) => supplier.name.split(/\s+/).filter(Boolean).join(" ").toLocaleLowerCase() === key,
      );
      if (found) return found;
      throw error;
    }
  },

  importFiles: async (entries) => {
    const ready = entries.filter((entry) => entry.supplier_id !== null);
    await Promise.all(
      ready.map(async (entry) => {
        const uploadId = await uploadPriceList(entry.file);
        const created = await createPriceList(entry.supplier_id as string, "price", uploadId, entry.comment);
        set((state) => ({ priceLists: [created, ...state.priceLists] }));
        void pollPriceList(created.id, set).catch(() => undefined);
      }),
    );
  },

  replaceFile: async (id, file) => {
    const uploadId = await uploadPriceList(file);
    const updated = await replacePriceList(id, uploadId);
    set((state) => ({
      priceLists: state.priceLists.map((list) => (list.id === id ? updated : list)),
      products: { ...state.products, [id]: [] },
    }));
    void pollPriceList(id, set).catch(() => undefined);
  },

  removePriceList: async (id) => {
    await deletePriceList(id);
    set((state) => {
      const products = { ...state.products };
      delete products[id];
      return { priceLists: state.priceLists.filter((list) => list.id !== id), products };
    });
  },
}));

async function pollPriceList(
  id: string,
  set: (partial: Partial<PricesState> | ((state: PricesState) => Partial<PricesState>)) => void,
): Promise<void> {
  for (let attempt = 0; attempt < POLL_ATTEMPTS; attempt += 1) {
    await wait();
    const current = await readPriceList(id);
    set((state) => ({
      priceLists: state.priceLists.map((list) => (list.id === id ? current : list)),
    }));
    if (current.status !== "processing") return;
  }
}
