import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  addDraftItems: vi.fn(),
  adjustDraftItemsQuantity: vi.fn(),
  createDraft: vi.fn(),
  deleteDraft: vi.fn(),
  listDrafts: vi.fn(),
  removeDraftItems: vi.fn(),
  sendDraft: vi.fn(),
  setDraftItemsQuantity: vi.fn(),
  setDraftQuantity: vi.fn(),
}));

vi.mock("../api/orders-api", () => api);

const { useStoreDraftsStore } = await import("./store");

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
  useStoreDraftsStore.setState({ drafts: [], activeDraftId: null });
});

describe("bulk draft item updates", () => {
  it("sets quantities with one request and stores the returned draft", async () => {
    api.setDraftItemsQuantity.mockResolvedValue(draftOut([draftItem("i1", 4), draftItem("i2", 4)]));

    await useStoreDraftsStore.getState().setItemsQuantity("draft-1", ["i1", "i2"], 4);

    expect(api.setDraftItemsQuantity).toHaveBeenCalledTimes(1);
    expect(api.setDraftItemsQuantity).toHaveBeenCalledWith("draft-1", ["i1", "i2"], 4);
    expect(useStoreDraftsStore.getState().drafts[0]?.items.map((item) => item.quantity)).toEqual([4, 4]);
  });

  it("adjusts quantities with one request", async () => {
    api.adjustDraftItemsQuantity.mockResolvedValue(draftOut([draftItem("i1", 3)]));

    await useStoreDraftsStore.getState().adjustItemsQuantity("draft-1", ["i1"], -1);

    expect(api.adjustDraftItemsQuantity).toHaveBeenCalledTimes(1);
    expect(api.adjustDraftItemsQuantity).toHaveBeenCalledWith("draft-1", ["i1"], -1);
    expect(api.setDraftQuantity).not.toHaveBeenCalled();
    expect(useStoreDraftsStore.getState().drafts[0]?.items[0]?.quantity).toBe(3);
  });

  it("removes all selected lines with one request", async () => {
    api.removeDraftItems.mockResolvedValue(draftOut([draftItem("i2", 1)]));

    await useStoreDraftsStore.getState().removeItems("draft-1", ["i1", "i2"]);

    expect(api.removeDraftItems).toHaveBeenCalledTimes(1);
    expect(api.removeDraftItems).toHaveBeenCalledWith("draft-1", ["i1", "i2"]);
    expect(useStoreDraftsStore.getState().drafts[0]?.items.map((item) => item.id)).toEqual(["i2"]);
  });

  it("does nothing for an empty selection", async () => {
    await useStoreDraftsStore.getState().removeItems("draft-1", []);
    await useStoreDraftsStore.getState().setItemsQuantity("draft-1", [], 2);
    await useStoreDraftsStore.getState().adjustItemsQuantity("draft-1", [], 1);

    expect(api.removeDraftItems).not.toHaveBeenCalled();
    expect(api.setDraftItemsQuantity).not.toHaveBeenCalled();
    expect(api.adjustDraftItemsQuantity).not.toHaveBeenCalled();
  });
});

describe("live reload of drafts", () => {
  const second = () => ({ ...draftOut([draftItem("i9", 1)]), id: "draft-2" });

  it("keeps the chosen draft chosen while it still exists", async () => {
    api.listDrafts.mockResolvedValue([draftOut([draftItem("i1", 1)]), second()]);
    useStoreDraftsStore.setState({ activeDraftId: "draft-2" });

    await useStoreDraftsStore.getState().load();
    expect(useStoreDraftsStore.getState().activeDraftId).toBe("draft-2");

    api.listDrafts.mockResolvedValue([draftOut([draftItem("i1", 1)])]);
    await useStoreDraftsStore.getState().load();
    expect(useStoreDraftsStore.getState().activeDraftId).toBe("draft-1");
  });

  it("drops an answer overtaken by a newer reload", async () => {
    let answerFirst: (value: unknown[]) => void = () => undefined;
    api.listDrafts
      .mockReturnValueOnce(new Promise((resolve) => (answerFirst = resolve)))
      .mockResolvedValueOnce([second()]);

    const first = useStoreDraftsStore.getState().load();
    await useStoreDraftsStore.getState().load();
    answerFirst([draftOut([draftItem("i1", 1)])]);
    await first;

    expect(useStoreDraftsStore.getState().drafts.map((order) => order.id)).toEqual(["draft-2"]);
  });
});

describe("sending and removing drafts", () => {
  it("shows no draft once it has been sent", async () => {
    api.listDrafts.mockResolvedValueOnce([draftOut([draftItem("i1", 1)])]).mockResolvedValueOnce([]);
    api.sendDraft.mockResolvedValue([{ id: "order-1" }, { id: "order-2" }]);
    await useStoreDraftsStore.getState().load();

    expect(await useStoreDraftsStore.getState().sendDraft("draft-1")).toBe(2);

    expect(useStoreDraftsStore.getState()).toMatchObject({ drafts: [], activeDraftId: null });
  });

  it("removes the chosen drafts and forgets the active one", async () => {
    api.listDrafts.mockResolvedValue([draftOut([draftItem("i1", 1)])]);
    api.deleteDraft.mockResolvedValue(undefined);
    await useStoreDraftsStore.getState().load();

    expect(await useStoreDraftsStore.getState().removeDrafts(["draft-1"])).toBe(1);

    expect(api.deleteDraft).toHaveBeenCalledWith("draft-1");
    expect(useStoreDraftsStore.getState()).toMatchObject({ drafts: [], activeDraftId: null });
  });
});
