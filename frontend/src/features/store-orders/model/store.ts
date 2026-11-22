import { create } from "zustand";

import { DEMO_STORE_ORDERS, NEXT_ORDER_NUMBER } from "../data/demo-orders";
import type { StoreOrder, StoreOrderStatus } from "../domain/order";
import { clampPrice, clampQuantity, draftIdOf, mergeItems, patchItems, splitDraft } from "./draft-items";

export interface AddOrderItemInput {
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
  nextNumber: number;
  /** The draft the catalogue and the order editor work with. */
  activeDraftId: string | null;
  addItems: (items: AddOrderItemInput[]) => string;
  selectDraft: (id: string) => void;
  updateQuantity: (orderId: string, itemId: string, quantity: number) => void;
  updatePrice: (orderId: string, itemId: string, price: number) => void;
  setItemsQuantity: (orderId: string, itemIds: string[], quantity: number) => void;
  adjustItemsQuantity: (orderId: string, itemIds: string[], delta: number) => void;
  removeItems: (orderId: string, itemIds: string[]) => void;
  sendDraft: (orderId: string) => number;
  setStatus: (id: string, status: StoreOrderStatus) => void;
  remove: (id: string) => void;
}

const newDraft = (number: string): StoreOrder => ({
  id: crypto.randomUUID(),
  number: `ЗК-${number}`,
  supplierId: "mixed",
  supplierName: "Новый заказ",
  createdAt: Date.now(),
  expectedAt: null,
  status: "draft",
  payment: "pending",
  delivery: "courier",
  items: [],
});

export const useStoreOrdersStore = create<StoreOrdersState>((set) => ({
  orders: DEMO_STORE_ORDERS,
  nextNumber: NEXT_ORDER_NUMBER,
  activeDraftId: draftIdOf(DEMO_STORE_ORDERS),

  addItems: (inputs) => {
    let draftId = "";
    set((state) => {
      let orders = state.orders;
      let nextNumber = state.nextNumber;
      let draft =
        orders.find((order) => order.id === state.activeDraftId && order.status === "draft") ??
        orders.find((order) => order.status === "draft");

      if (!draft) {
        draft = newDraft(String(nextNumber));
        nextNumber += 1;
        orders = [draft, ...orders];
      }

      draftId = draft.id;
      const patched = patchItems(draft, mergeItems(draft, inputs));
      orders = orders.map((order) => (order.id === draft?.id ? patched : order));
      return { orders, nextNumber, activeDraftId: draft.id };
    });
    return draftId;
  },

  selectDraft: (id) => set({ activeDraftId: id }),

  updateQuantity: (orderId, itemId, quantity) =>
    set((state) => ({
      orders: state.orders.map((order) =>
        order.id === orderId
          ? {
              ...order,
              items: order.items.map((item) =>
                item.id === itemId ? { ...item, quantity: clampQuantity(quantity) } : item,
              ),
            }
          : order,
      ),
    })),

  updatePrice: (orderId, itemId, price) =>
    set((state) => ({
      orders: state.orders.map((order) =>
        order.id === orderId
          ? {
              ...order,
              items: order.items.map((item) => (item.id === itemId ? { ...item, price: clampPrice(price) } : item)),
            }
          : order,
      ),
    })),

  setItemsQuantity: (orderId, itemIds, quantity) => {
    const ids = new Set(itemIds);
    const next = clampQuantity(quantity);
    set((state) => ({
      orders: state.orders.map((order) =>
        order.id === orderId
          ? { ...order, items: order.items.map((item) => (ids.has(item.id) ? { ...item, quantity: next } : item)) }
          : order,
      ),
    }));
  },

  adjustItemsQuantity: (orderId, itemIds, delta) => {
    const ids = new Set(itemIds);
    set((state) => ({
      orders: state.orders.map((order) =>
        order.id === orderId
          ? {
              ...order,
              items: order.items.map((item) =>
                ids.has(item.id) ? { ...item, quantity: clampQuantity(item.quantity + delta) } : item,
              ),
            }
          : order,
      ),
    }));
  },

  removeItems: (orderId, itemIds) => {
    const ids = new Set(itemIds);
    set((state) => {
      const order = state.orders.find((item) => item.id === orderId);
      if (!order) return state;
      const items = order.items.filter((item) => !ids.has(item.id));
      if (items.length === 0) {
        const orders = state.orders.filter((item) => item.id !== orderId);
        return {
          orders,
          activeDraftId: state.activeDraftId === orderId ? draftIdOf(orders) : state.activeDraftId,
        };
      }
      const patched = patchItems(order, items);
      return { orders: state.orders.map((item) => (item.id === orderId ? patched : item)) };
    });
  },

  sendDraft: (orderId) => {
    let created = 0;
    set((state) => {
      const split = splitDraft(state, orderId);
      if (!split) return state;
      created = split.created;
      return { orders: split.orders, nextNumber: split.nextNumber, activeDraftId: split.activeDraftId };
    });
    return created;
  },

  setStatus: (id, status) =>
    set((state) => ({
      orders: state.orders.map((order) =>
        order.id === id
          ? {
              ...order,
              status,
              payment: status === "delivered" ? "paid" : order.payment,
              expectedAt:
                status === "sent" && order.expectedAt === null ? Date.now() + 3 * 86_400_000 : order.expectedAt,
            }
          : order,
      ),
    })),

  remove: (id) =>
    set((state) => {
      const orders = state.orders.filter((order) => order.id !== id);
      return { orders, activeDraftId: state.activeDraftId === id ? draftIdOf(orders) : state.activeDraftId };
    }),
}));
