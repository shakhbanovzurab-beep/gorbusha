import type { AddOrderItemInput } from "@/features/store-orders/model/store";

import type { StoreProductRow } from "../model/products";

/** Backend limit for one draft items request (`DraftItemsIn`). */
export const ORDER_ITEMS_BATCH = 200;

/** The catalogue row as one line of the active draft. */
export const rowToOrderItem = (row: StoreProductRow, quantity: number): AddOrderItemInput => ({
  productId: row.productId,
  productKey: row.product.key,
  name: row.product.name,
  sku: row.best.sku,
  price: row.price,
  quantity,
  supplierId: row.best.supplierId,
  supplierName: row.best.supplierName,
});

export interface BulkOrderProgress {
  added: number;
  rowKeys: string[];
}

/** Adds rows to the draft in backend-sized batches and reports each completed batch. */
export async function addRowsToOrder(
  rows: StoreProductRow[],
  quantity: number,
  addItems: (items: AddOrderItemInput[]) => Promise<unknown>,
  onProgress?: (progress: BulkOrderProgress) => void,
): Promise<BulkOrderProgress> {
  const progress: BulkOrderProgress = { added: 0, rowKeys: [] };
  const batches = Array.from({ length: Math.ceil(rows.length / ORDER_ITEMS_BATCH) }, (_, index) =>
    rows.slice(index * ORDER_ITEMS_BATCH, (index + 1) * ORDER_ITEMS_BATCH),
  );
  const addBatch = async (index: number): Promise<BulkOrderProgress> => {
    const batch = batches[index];
    if (batch === undefined) return progress;
    await addItems(batch.map((row) => rowToOrderItem(row, quantity)));
    progress.added += batch.length;
    const rowKeys = batch.map((row) => row.rowKey);
    progress.rowKeys.push(...rowKeys);
    onProgress?.({ added: progress.added, rowKeys });
    return addBatch(index + 1);
  };
  return addBatch(0);
}
