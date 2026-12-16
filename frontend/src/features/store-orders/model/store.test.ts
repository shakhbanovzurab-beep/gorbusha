import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  addDraftItems: vi.fn(),
  adjustDraftItemsQuantity: vi.fn(),
  cancelOrder: vi.fn(),
  createDraft: vi.fn(),
  deleteDraft: vi.fn(),
  deleteOrder: vi.fn(),
  deleteOrders: vi.fn(),
  listDrafts: vi.fn(),
  listOrders: vi.fn(),
  removeDraftItems: vi.fn(),
  sendDraft: vi.fn(),
  setDraftItemsQuantity: vi.fn(),
  setDraftQuantity: vi.fn(),
  transitionOrder: vi.fn(),
  transitionOrders: vi.fn(),
}));

vi.mock("../api/orders-api", () => api);

const { useStoreOrdersStore } = await import("./store");

const draftItem = (id: string, quantity: number) => ({
  id,
  supplier_id: "supplier-1",
  supplier_name: "Поставщик",
  product_id: `product-${id}`,
  name: `Товар ${id}`,
  sku: null,
  quantity,
  price: "100.00",
  currency: "RUB",
});

const draftOut = (items: ReturnType<typeof draftItem>[]) => ({
  id: "draft-1",
  status: "open",
  delivery: "courier",
  payment: "pending",
  comment: "",
  items,
  total: "100.00",
  units: items.reduce((sum, item) => sum + item.quantity, 0),
  supplier_count: 1,
  created_at: "2026-12-16T13:00:00Z",
  updated_at: "2026-12-16T13:00:00Z",
});

beforeEach(() => {
  vi.clearAllMocks();
  useStoreOrdersStore.setState({ orders: [], activeDraftId: null });
});

describe("bulk draft item updates", () => {
  it("sets quantities with one request and stores the returned draft", async () => {
    api.setDraftItemsQuantity.mockResolvedValue(draftOut([draftItem("i1", 4), draftItem("i2", 4)]));

    await useStoreOrdersStore.getState().setItemsQuantity("draft-1", ["i1", "i2"], 4);

    expect(api.setDraftItemsQuantity).toHaveBeenCalledTimes(1);
    expect(api.setDraftItemsQuantity).toHaveBeenCalledWith("draft-1", ["i1", "i2"], 4);
    expect(useStoreOrdersStore.getState().orders[0]?.items.map((item) => item.quantity)).toEqual([4, 4]);
  });

  it("adjusts quantities with one request", async () => {
    api.adjustDraftItemsQuantity.mockResolvedValue(draftOut([draftItem("i1", 3)]));

    await useStoreOrdersStore.getState().adjustItemsQuantity("draft-1", ["i1"], -1);

    expect(api.adjustDraftItemsQuantity).toHaveBeenCalledTimes(1);
    expect(api.adjustDraftItemsQuantity).toHaveBeenCalledWith("draft-1", ["i1"], -1);
    expect(api.setDraftQuantity).not.toHaveBeenCalled();
    expect(useStoreOrdersStore.getState().orders[0]?.items[0]?.quantity).toBe(3);
  });

  it("removes all selected lines with one request", async () => {
    api.removeDraftItems.mockResolvedValue(draftOut([draftItem("i2", 1)]));

    await useStoreOrdersStore.getState().removeItems("draft-1", ["i1", "i2"]);

    expect(api.removeDraftItems).toHaveBeenCalledTimes(1);
    expect(api.removeDraftItems).toHaveBeenCalledWith("draft-1", ["i1", "i2"]);
    expect(useStoreOrdersStore.getState().orders[0]?.items.map((item) => item.id)).toEqual(["i2"]);
  });

  it("does nothing for an empty selection", async () => {
    await useStoreOrdersStore.getState().removeItems("draft-1", []);
    await useStoreOrdersStore.getState().setItemsQuantity("draft-1", [], 2);
    await useStoreOrdersStore.getState().adjustItemsQuantity("draft-1", [], 1);

    expect(api.removeDraftItems).not.toHaveBeenCalled();
    expect(api.setDraftItemsQuantity).not.toHaveBeenCalled();
    expect(api.adjustDraftItemsQuantity).not.toHaveBeenCalled();
  });
});
