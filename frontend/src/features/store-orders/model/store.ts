import { create } from "zustand";

import {
  addDraftItems,
  cancelOrder,
  createDraft,
  deleteDraft,
  listDrafts,
  listOrders,
  removeDraftItem,
  sendDraft,
  setDraftQuantity,
  transitionOrder,
} from "../api/orders-api";
import type { StoreOrder, StoreOrderStatus } from "../domain/order";
import { draftOf, orderOf } from "./order-map";

export interface AddOrderItemInput {
  productId: string;
  productKey: string;
  name: string;
  sku: string | null;
  price: number;
  quantity: number;
  supplierId: string;
  supplierName: string;
}

interface StoreOrdersState {
  orders: StoreOrder[];
  /** The draft the catalogue and the order editor work with. */
  activeDraftId: string | null;
  loading: boolean;
  loaded: boolean;
  load: () => Promise<void>;
  addItems: (items: AddOrderItemInput[]) => Promise<string>;
  selectDraft: (id: string) => void;
  updateQuantity: (orderId: string, itemId: string, quantity: number) => Promise<void>;
  setItemsQuantity: (orderId: string, itemIds: string[], quantity: number) => Promise<void>;
  adjustItemsQuantity: (orderId: string, itemIds: string[], delta: number) => Promise<void>;
  removeItems: (orderId: string, itemIds: string[]) => Promise<void>;
  sendDraft: (orderId: string) => Promise<number>;
  setStatus: (id: string, status: StoreOrderStatus) => Promise<void>;
  remove: (id: string) => Promise<void>;
}

const upsert = (orders: StoreOrder[], order: StoreOrder): StoreOrder[] => {
  const exists = orders.some((item) => item.id === order.id);
  return exists ? orders.map((item) => (item.id === order.id ? order : item)) : [order, ...orders];
};

export const useStoreOrdersStore = create<StoreOrdersState>((set, get) => ({
  orders: [],
  activeDraftId: null,
  loading: false,
  loaded: false,

  load: async () => {
    set({ loading: true });
    try {
      const [drafts, orders] = await Promise.all([listDrafts(), listOrders()]);
      const mapped = [...drafts.map(draftOf), ...orders.map(orderOf)];
      const draft = mapped.find((order) => order.status === "draft");
      set({
        orders: mapped,
        activeDraftId: draft?.id ?? null,
        loaded: true,
        loading: false,
      });
    } catch (error) {
      set({ loading: false, loaded: true });
      throw error;
    }
  },

  addItems: async (inputs) => {
    let draft = get().orders.find((order) => order.status === "draft" && order.id === get().activeDraftId);
    if (!draft) {
      const created = await createDraft();
      draft = draftOf(created);
      set((state) => ({
        orders: upsert(state.orders, draft as StoreOrder),
        activeDraftId: draft?.id ?? null,
      }));
    }
    const next = await addDraftItems(
      draft.id,
      inputs.map((item) => ({
        supplier_id: item.supplierId,
        product_id: item.productId,
        quantity: item.quantity,
      })),
    );
    const mapped = draftOf(next);
    set((state) => ({ orders: upsert(state.orders, mapped), activeDraftId: mapped.id }));
    return mapped.id;
  },

  selectDraft: (id) => set({ activeDraftId: id }),

  updateQuantity: async (orderId, itemId, quantity) => {
    const next = draftOf(await setDraftQuantity(orderId, itemId, quantity));
    set((state) => ({ orders: upsert(state.orders, next) }));
  },

  setItemsQuantity: async (orderId, itemIds, quantity) => {
    await Promise.all(itemIds.map((itemId) => setDraftQuantity(orderId, itemId, quantity)));
    await get().load();
  },

  adjustItemsQuantity: async (orderId, itemIds, delta) => {
    const order = get().orders.find((item) => item.id === orderId);
    if (!order) return;
    const chosen = new Set(itemIds);
    await Promise.all(
      order.items
        .filter((item) => chosen.has(item.id))
        .map((item) => setDraftQuantity(orderId, item.id, item.quantity + delta)),
    );
    await get().load();
  },

  removeItems: async (orderId, itemIds) => {
    await Promise.all(itemIds.map((itemId) => removeDraftItem(orderId, itemId)));
    await get().load();
  },

  sendDraft: async (orderId) => {
    const created = await sendDraft(orderId);
    await get().load();
    return created.length;
  },

  setStatus: async (id, status) => {
    if (status === "cancelled") await cancelOrder(id);
    else if (status !== "draft") await transitionOrder(id, status);
    await get().load();
  },

  remove: async (id) => {
    await deleteDraft(id);
    set((state) => {
      const orders = state.orders.filter((order) => order.id !== id);
      return {
        orders,
        activeDraftId: state.activeDraftId === id ? null : state.activeDraftId,
      };
    });
  },
}));
