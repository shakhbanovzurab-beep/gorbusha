import { uploadPriceList } from "@/features/prices/api/prices-api";
import type { PriceList, PriceStatus } from "@/features/prices/domain/contracts";

import {
  createStorePriceList,
  deleteStorePriceList,
  listStorePriceLists,
  readStorePriceList,
  replaceStorePriceListFile,
  type StorePriceListOut,
} from "../api/price-lists-api";
import { POLL_INTERVAL_MS, POLL_LIMIT_MS } from "../domain/import-job";

export interface StorePriceList extends PriceList {
  errorCode: string | null;
}

export interface StorePriceListProduct {
  id: string;
  sku: string;
  name: string;
  category: string;
  purchasePrice: number | null;
  retailPrice: number | null;
  stock: number;
}

export interface StorePriceListDetail {
  priceList: StorePriceList;
  products: StorePriceListProduct[];
}

function mapPriceList(row: StorePriceListOut): StorePriceList {
  return {
    id: row.id,
    kind: "price",
    file_name: row.file_name,
    file_size: row.file_size,
    supplier_id: "",
    comment: "",
    items_count: row.items_count,
    uploaded_at: row.uploaded_at,
    status: row.status as PriceStatus,
    errorCode: row.error_code ?? null,
  };
}

export async function loadPriceLists(): Promise<StorePriceList[]> {
  const page = await listStorePriceLists();
  return page.items.map(mapPriceList);
}

export async function createPriceListFile(file: File): Promise<StorePriceList> {
  const uploadId = await uploadPriceList(file);
  return mapPriceList(await createStorePriceList(uploadId));
}

export async function replacePriceListFile(id: string, file: File): Promise<StorePriceList> {
  const uploadId = await uploadPriceList(file);
  return mapPriceList(await replaceStorePriceListFile(id, uploadId));
}

export async function removePriceList(id: string): Promise<void> {
  await deleteStorePriceList(id);
}

export async function openPriceList(id: string): Promise<StorePriceListDetail> {
  const detail = await readStorePriceList(id);
  return {
    priceList: mapPriceList(detail.price_list),
    products: detail.products.map((item) => ({
      id: item.id,
      sku: item.sku,
      name: item.name,
      category: item.category,
      purchasePrice: item.purchase_price === null ? null : Number(item.purchase_price),
      retailPrice: item.retail_price === null ? null : Number(item.retail_price),
      stock: item.stock,
    })),
  };
}

export async function waitPriceList(id: string): Promise<StorePriceList> {
  const deadline = Date.now() + POLL_LIMIT_MS;
  let current = await openPriceList(id);
  while (current.priceList.status === "processing") {
    if (Date.now() > deadline) throw new Error("Импорт идёт дольше обычного — обновите страницу позже.");
    await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS));
    current = await openPriceList(id);
  }
  return current.priceList;
}
