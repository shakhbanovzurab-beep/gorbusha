import { create } from "zustand";

import {
  addDraftItems,
  adjustDraftItemsQuantity,
  cancelOrder,
  createDraft,
  deleteDraft,
  deleteOrder,
  deleteOrders,
  listDrafts,
  listOrders,
  removeDraftItems,
  sendDraft,
  setDraftItemsQuantity,
  setDraftQuantity,
  transitionOrder,
  transitionOrders,
} from "../api/orders-api";
import type { StoreOrder, StoreOrderStatus, StorePaymentStatus } from "../domain/order";
import { draftOf, keptDraftId, orderOf } from "./order-map";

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
  applyStatus: (id: string, status: StoreOrderStatus, payment?: StorePaymentStatus) => void;
  remove: (id: string) => Promise<void>;
  removeMany: (ids: string[]) => Promise<number>;
  bulkTransition: (
    ids: string[],
    status: Exclude<StoreOrderStatus, "draft">,
  ) => Promise<{ updated: number; skipped: number }>;
}

const upsert = (orders: StoreOrder[], order: StoreOrder): StoreOrder[] => {
  const exists = orders.some((item) => item.id === order.id);
  return exists ? orders.map((item) => (item.id === order.id ? order : item)) : [order, ...orders];
};

// Перечитывание идёт и по таймеру, и после действий: ответ, обогнанный более новым, отбрасывается.
let loadId = 0;

export const useStoreOrdersStore = create<StoreOrdersState>((set, get) => ({
  orders: [],
  activeDraftId: null,
  loading: false,
  loaded: false,

  load: async () => {
    const id = ++loadId;
    set({ loading: true });
    try {
      const [drafts, orders] = await Promise.all([listDrafts(), listOrders()]);
      if (id !== loadId) return;
      const mapped = [...drafts.map(draftOf), ...orders.map(orderOf)];
      set((state) => ({
        orders: mapped,
        activeDraftId: keptDraftId(mapped, state.activeDraftId),
        loaded: true,
        loading: false,
      }));
    } catch (error) {
      if (id === loadId) set({ loading: false, loaded: true });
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
    if (itemIds.length === 0) return;
    const next = draftOf(await setDraftItemsQuantity(orderId, itemIds, quantity));
    set((state) => ({ orders: upsert(state.orders, next) }));
  },

  adjustItemsQuantity: async (orderId, itemIds, delta) => {
    if (itemIds.length === 0) return;
    const next = draftOf(await adjustDraftItemsQuantity(orderId, itemIds, delta));
    set((state) => ({ orders: upsert(state.orders, next) }));
  },

  removeItems: async (orderId, itemIds) => {
    if (itemIds.length === 0) return;
    const next = draftOf(await removeDraftItems(orderId, itemIds));
    set((state) => ({ orders: upsert(state.orders, next) }));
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

  applyStatus: (id, status, payment) =>
    set((state) => ({
      orders: state.orders.map((order) =>
        order.id === id ? { ...order, status, payment: payment ?? order.payment } : order,
      ),
    })),

  remove: async (id) => {
    const order = get().orders.find((item) => item.id === id);
    if (order?.status === "draft") await deleteDraft(id);
    else await deleteOrder(id);
    set((state) => {
      const orders = state.orders.filter((item) => item.id !== id);
      return {
        orders,
        activeDraftId: state.activeDraftId === id ? null : state.activeDraftId,
      };
    });
  },

  removeMany: async (ids) => {
    const chosen = new Set(ids);
    const drafts = get().orders.filter((item) => chosen.has(item.id) && item.status === "draft");
    const persisted = [...chosen].filter((id) =>
      get().orders.some((item) => item.id === id && item.status !== "draft"),
    );
    await Promise.all(drafts.map((item) => deleteDraft(item.id)));
    const deleted = persisted.length > 0 ? (await deleteOrders(persisted)).deleted : 0;
    const removed = new Set([...drafts.map((item) => item.id), ...persisted]);
    set((state) => ({
      orders: state.orders.filter((item) => !removed.has(item.id)),
      activeDraftId: state.activeDraftId && removed.has(state.activeDraftId) ? null : state.activeDraftId,
    }));
    return deleted + drafts.length;
  },

  bulkTransition: async (ids, status) => {
    const result = await transitionOrders(ids, status);
    await get().load();
    return result;
  },
}));
