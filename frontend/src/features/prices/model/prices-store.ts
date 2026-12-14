import { create } from "zustand";

import { ApiError } from "@/lib/api/errors";

import {
  createPriceList,
  createVendor,
  deletePriceList,
  deleteVendor,
  listPriceLists,
  listVendors,
  readPriceList,
  reassignPriceList as reassignPriceListRequest,
  refreshPriceList,
  renameVendor,
  replacePriceList,
  uploadPriceList,
} from "../api/prices-api";
import type { ImportEntry, PriceList, PriceProduct, Supplier } from "../domain/contracts";
import { kindOfPriceFile } from "../domain/contracts";

interface PricesState {
  suppliers: Supplier[];
  priceLists: PriceList[];
  /** Products of every price list, by list id; the catalogue reads the API in G1.8b. */
  products: Record<string, PriceProduct[]>;
  /** Grows when a price list finishes parsing, so the catalogue reloads its rows. */
  catalogRevision: number;
  load: () => Promise<void>;
  addSupplier: (name: string) => Promise<Supplier>;
  renameSupplier: (id: string, name: string) => Promise<void>;
  removeSupplier: (id: string) => Promise<void>;
  importFiles: (entries: ImportEntry[], onProgress?: (key: string, share: number) => void) => Promise<void>;
  replaceFile: (id: string, file: File) => Promise<void>;
  refreshPriceList: (id: string) => Promise<void>;
  reassignPriceList: (id: string, supplierId: string) => Promise<void>;
  removePriceList: (id: string) => Promise<void>;
}

const POLL_INTERVAL_MS = 1200;
const POLL_ATTEMPTS = 50;

const wait = () => new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS));

export const usePricesStore = create<PricesState>((set, get) => ({
  suppliers: [],
  priceLists: [],
  products: {},
  catalogRevision: 0,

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

  renameSupplier: async (id, name) => {
    const updated = await renameVendor(id, name);
    set((state) => ({
      suppliers: state.suppliers.map((supplier) => (supplier.id === id ? updated : supplier)),
    }));
  },

  removeSupplier: async (id) => {
    await deleteVendor(id);
    set((state) => {
      const products = { ...state.products };
      for (const list of state.priceLists) {
        if (list.supplier_id === id) delete products[list.id];
      }
      return {
        suppliers: state.suppliers.filter((supplier) => supplier.id !== id),
        priceLists: state.priceLists.filter((list) => list.supplier_id !== id),
        products,
        catalogRevision: state.catalogRevision + 1,
      };
    });
  },

  importFiles: async (entries, onProgress) => {
    if (entries.length === 0) return;
    // Поставщик первого звена — сам аккаунт: файлы не спрашивают источник, но API хранит его для истории.
    const supplier = get().suppliers[0] ?? (await get().addSupplier("Основной поставщик"));
    await Promise.all(
      entries.map(async (entry) => {
        const uploadId = await uploadPriceList(entry.file, (share) => onProgress?.(entry.key, share));
        const created = await createPriceList(supplier.id, kindOfPriceFile(entry.name), uploadId, entry.comment);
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

  reassignPriceList: async (id, supplierId) => {
    const updated = await reassignPriceListRequest(id, supplierId);
    set((state) => ({
      priceLists: state.priceLists.map((list) => (list.id === id ? updated : list)),
      catalogRevision: state.catalogRevision + 1,
    }));
  },

  refreshPriceList: async (id) => {
    const updated = await refreshPriceList(id);
    set((state) => ({
      priceLists: state.priceLists.map((list) => (list.id === id ? updated : list)),
    }));
    void pollPriceList(id, set).catch(() => undefined);
  },

  removePriceList: async (id) => {
    await deletePriceList(id);
    set((state) => {
      const products = { ...state.products };
      delete products[id];
      return {
        priceLists: state.priceLists.filter((list) => list.id !== id),
        products,
        catalogRevision: state.catalogRevision + 1,
      };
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
    set((state) => {
      const previous = state.priceLists.find((list) => list.id === id);
      const finished = previous?.status === "processing" && current.status !== "processing";
      return {
        priceLists: state.priceLists.map((list) => (list.id === id ? current : list)),
        catalogRevision: finished ? state.catalogRevision + 1 : state.catalogRevision,
      };
    });
    if (current.status !== "processing") return;
  }
}
