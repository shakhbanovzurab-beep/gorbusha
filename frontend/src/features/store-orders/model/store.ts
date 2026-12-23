import { create } from "zustand";

import {
  addDraftItems,
  adjustDraftItemsQuantity,
  createDraft,
  deleteDraft,
  listDrafts,
  removeDraftItems,
  sendDraft,
  setDraftItemsQuantity,
  setDraftQuantity,
} from "../api/orders-api";
import type { StoreOrder } from "../domain/order";
import { draftOf, keptDraftId } from "./order-map";

export interface AddOrderItemInput {
  productId: string;
  productKey: string;
  name: string;
  sku: string | null;
  /** Страна, у которой своя цена и остаток; без неё берётся лучшее предложение карточки. */
  country?: string;
  price: number;
  quantity: number;
  supplierId: string;
  supplierName: string;
}

/** Черновики закупки: их собирают каталог и лист черновика. Отправленные заказы читает `model/orders.ts`. */
interface StoreDraftsState {
  drafts: StoreOrder[];
  /** The draft the catalogue and the order editor work with. */
  activeDraftId: string | null;
  load: () => Promise<void>;
  addItems: (items: AddOrderItemInput[]) => Promise<string>;
  selectDraft: (id: string) => void;
  updateQuantity: (orderId: string, itemId: string, quantity: number) => Promise<void>;
  setItemsQuantity: (orderId: string, itemIds: string[], quantity: number) => Promise<void>;
  adjustItemsQuantity: (orderId: string, itemIds: string[], delta: number) => Promise<void>;
  removeItems: (orderId: string, itemIds: string[]) => Promise<void>;
  sendDraft: (orderId: string) => Promise<number>;
  removeDrafts: (ids: string[]) => Promise<number>;
}

const upsert = (drafts: StoreOrder[], draft: StoreOrder): StoreOrder[] => {
  const exists = drafts.some((item) => item.id === draft.id);
  return exists ? drafts.map((item) => (item.id === draft.id ? draft : item)) : [draft, ...drafts];
};

// Перечитывание идёт и по таймеру, и после действий: ответ, обогнанный более новым, отбрасывается.
let loadId = 0;

export const useStoreDraftsStore = create<StoreDraftsState>((set, get) => ({
  drafts: [],
  activeDraftId: null,

  load: async () => {
    const id = ++loadId;
    const drafts = (await listDrafts()).map(draftOf);
    if (id !== loadId) return;
    set((state) => ({ drafts, activeDraftId: keptDraftId(drafts, state.activeDraftId) }));
  },

  addItems: async (inputs) => {
    let draft = get().drafts.find((item) => item.id === get().activeDraftId);
    if (!draft) {
      const created = await createDraft();
      draft = draftOf(created);
      set((state) => ({
        drafts: upsert(state.drafts, draft as StoreOrder),
        activeDraftId: draft?.id ?? null,
      }));
    }
    const next = await addDraftItems(
      draft.id,
      inputs.map((item) => ({
        supplier_id: item.supplierId,
        product_id: item.productId,
        quantity: item.quantity,
        ...(item.country === undefined ? {} : { country: item.country }),
      })),
    );
    const mapped = draftOf(next);
    set((state) => ({ drafts: upsert(state.drafts, mapped), activeDraftId: mapped.id }));
    return mapped.id;
  },

  selectDraft: (id) => set({ activeDraftId: id }),

  updateQuantity: async (orderId, itemId, quantity) => {
    const next = draftOf(await setDraftQuantity(orderId, itemId, quantity));
    set((state) => ({ drafts: upsert(state.drafts, next) }));
  },

  setItemsQuantity: async (orderId, itemIds, quantity) => {
    if (itemIds.length === 0) return;
    const next = draftOf(await setDraftItemsQuantity(orderId, itemIds, quantity));
    set((state) => ({ drafts: upsert(state.drafts, next) }));
  },

  adjustItemsQuantity: async (orderId, itemIds, delta) => {
    if (itemIds.length === 0) return;
    const next = draftOf(await adjustDraftItemsQuantity(orderId, itemIds, delta));
    set((state) => ({ drafts: upsert(state.drafts, next) }));
  },

  removeItems: async (orderId, itemIds) => {
    if (itemIds.length === 0) return;
    const next = draftOf(await removeDraftItems(orderId, itemIds));
    set((state) => ({ drafts: upsert(state.drafts, next) }));
  },

  sendDraft: async (orderId) => {
    const created = await sendDraft(orderId);
    await get().load();
    return created.length;
  },

  removeDrafts: async (ids) => {
    await Promise.all(ids.map((id) => deleteDraft(id)));
    const removed = new Set(ids);
    set((state) => {
      const drafts = state.drafts.filter((item) => !removed.has(item.id));
      return { drafts, activeDraftId: keptDraftId(drafts, state.activeDraftId) };
    });
    return ids.length;
  },
}));
