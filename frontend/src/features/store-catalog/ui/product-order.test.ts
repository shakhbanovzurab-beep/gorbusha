import { describe, expect, it, vi } from "vitest";

import type { StoreProductRow } from "../model/products";
import { addRowsToOrder, ORDER_ITEMS_BATCH } from "./product-order";

const row = (index: number) =>
  ({
    rowKey: `row-${index}`,
    productId: `product-${index}`,
    product: { key: `key-${index}`, name: `name-${index}` },
    best: { sku: null, supplierId: `supplier-${index}`, supplierName: `supplier-name-${index}` },
    price: 100 + index,
  }) as StoreProductRow;

describe("addRowsToOrder", () => {
  it("splits a large selection into backend-sized sequential batches", async () => {
    const rows = Array.from({ length: ORDER_ITEMS_BATCH + 5 }, (_, index) => row(index));
    const sizes: number[] = [];
    const progress: number[] = [];
    const addItems = vi.fn(async (items: { productId: string; quantity: number }[]) => {
      sizes.push(items.length);
      expect(items.every((item) => item.quantity === 3)).toBe(true);
      return "draft";
    });

    const result = await addRowsToOrder(rows, 3, addItems, (batch) => progress.push(batch.added));

    expect(sizes).toEqual([ORDER_ITEMS_BATCH, 5]);
    expect(progress).toEqual([ORDER_ITEMS_BATCH, rows.length]);
    expect(result).toEqual({ added: rows.length, rowKeys: rows.map((item) => item.rowKey) });
  });

  it("reports completed batches before a later batch fails", async () => {
    const rows = Array.from({ length: ORDER_ITEMS_BATCH * 2 }, (_, index) => row(index));
    const progress: number[] = [];
    const addItems = vi.fn().mockResolvedValueOnce("draft").mockRejectedValueOnce(new Error("422"));

    await expect(addRowsToOrder(rows, 1, addItems, (batch) => progress.push(batch.added))).rejects.toThrow("422");
    expect(progress).toEqual([ORDER_ITEMS_BATCH]);
  });
});
