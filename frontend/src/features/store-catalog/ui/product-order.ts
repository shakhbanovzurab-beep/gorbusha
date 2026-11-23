import type { AddOrderItemInput } from "@/features/store-orders/model/store";

import type { StoreProductRow } from "../model/products";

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
