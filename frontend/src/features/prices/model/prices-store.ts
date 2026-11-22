import { create } from "zustand";

import { DEMO_PRICE_LISTS, DEMO_SUPPLIERS } from "../data/demo-prices";
import { DEMO_PRODUCT_POOL, DEMO_PRODUCTS } from "../data/demo-products";
import type { ImportEntry, PriceList, PriceProduct, Supplier } from "../domain/contracts";

/** A file picked for import, already tied to its supplier. */
interface PendingFile {
  name: string;
  size: number;
  supplier_id: string;
  comment: string;
}

interface PricesState {
  suppliers: Supplier[];
  priceLists: PriceList[];
  /** Products of every price list, by list id; the parser fills them once an import settles. */
  products: Record<string, PriceProduct[]>;
  /** Adds a supplier unless one with the same name (ignoring case and spaces) exists; returns it either way. */
  addSupplier: (name: string) => Supplier;
  importFiles: (entries: ImportEntry[]) => void;
  replaceFile: (id: string, file: { name: string; size: number }) => void;
  removePriceList: (id: string) => void;
}

// The parser is not connected yet, so an import finishes on a timer with a demo set of products. When the
// importer API lands, `importFiles` and `replaceFile` become requests and the statuses come from the server.
const FINISH_DELAY_MS = 2400;
const SAMPLE_SIZE = 8;

const findSupplier = (suppliers: Supplier[], name: string) =>
  suppliers.find((supplier) => supplier.name.trim().toLocaleLowerCase() === name.trim().toLocaleLowerCase());

const cloneProduct = (product: PriceProduct): PriceProduct => ({
  ...product,
  id: crypto.randomUUID(),
  offers: product.offers.map((offer) => ({ ...offer, id: crypto.randomUUID() })),
});

/** A stand-in for the parser: a handful of real products, copied so each import gets its own ids. */
const sampleProducts = (): PriceProduct[] =>
  [...DEMO_PRODUCT_POOL]
    .sort(() => Math.random() - 0.5)
    .slice(0, SAMPLE_SIZE)
    .map(cloneProduct);

const settleLater = (id: string) => {
  setTimeout(() => {
    const products = sampleProducts();
    usePricesStore.setState((state) => {
      const target = state.priceLists.find((list) => list.id === id);
      if (!target || target.status !== "processing") return state;
      return {
        priceLists: state.priceLists.map((list) =>
          list.id === id ? { ...list, status: "ready", items_count: products.length } : list,
        ),
        products: { ...state.products, [id]: products },
      };
    });
  }, FINISH_DELAY_MS);
};

const pendingOf = (entries: ImportEntry[]): PendingFile[] =>
  entries.flatMap((entry) =>
    entry.supplier_id
      ? [{ name: entry.name, size: entry.size, supplier_id: entry.supplier_id, comment: entry.comment }]
      : [],
  );

const newPriceList = (file: PendingFile, index: number): PriceList => ({
  id: crypto.randomUUID(),
  kind: "price",
  file_name: file.name,
  file_size: file.size,
  supplier_id: file.supplier_id,
  comment: file.comment,
  items_count: 0,
  // Imports of one batch keep their order: the first file is the newest by a second.
  uploaded_at: new Date(Date.now() - index * 1000).toISOString(),
  status: "processing",
});

export const usePricesStore = create<PricesState>((set, get) => ({
  suppliers: DEMO_SUPPLIERS,
  priceLists: DEMO_PRICE_LISTS,
  products: DEMO_PRODUCTS,

  addSupplier: (name) => {
    const trimmed = name.trim();
    const existing = findSupplier(get().suppliers, trimmed);
    if (existing) return existing;
    const supplier: Supplier = { id: crypto.randomUUID(), name: trimmed };
    set((state) => ({ suppliers: [...state.suppliers, supplier] }));
    return supplier;
  },

  importFiles: (entries) => {
    const added = pendingOf(entries).map(newPriceList);
    if (added.length === 0) return;
    set((state) => ({ priceLists: [...added, ...state.priceLists] }));
    for (const list of added) settleLater(list.id);
  },

  replaceFile: (id, file) => {
    set((state) => ({
      priceLists: state.priceLists.map((list) =>
        list.id === id
          ? {
              ...list,
              file_name: file.name,
              file_size: file.size,
              items_count: 0,
              uploaded_at: new Date().toISOString(),
              status: "processing",
            }
          : list,
      ),
      products: { ...state.products, [id]: [] },
    }));
    settleLater(id);
  },

  removePriceList: (id) => {
    set((state) => {
      const products = { ...state.products };
      delete products[id];
      return { priceLists: state.priceLists.filter((list) => list.id !== id), products };
    });
  },
}));
