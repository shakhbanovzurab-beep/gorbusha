import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { PriceList, PriceListKind, Supplier } from "../domain/contracts";
import { putPart } from "./part-upload";

type PriceListOut = components["schemas"]["PriceListOut"];
type VendorOut = components["schemas"]["VendorOut"];

const PRICE_CONTENT_TYPES: Record<string, string> = {
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  xls: "application/vnd.ms-excel",
  csv: "text/csv",
};

function contentTypeOf(file: File): string {
  if (file.type) return file.type;
  const extension = file.name.split(".").pop()?.toLocaleLowerCase() ?? "";
  return PRICE_CONTENT_TYPES[extension] ?? "application/octet-stream";
}

/** Upload the price list straight to S3 and complete the multipart upload; the upload id is the handle. */
export async function uploadPriceList(file: File, onProgress?: (share: number) => void): Promise<string> {
  const answer = await dataOf(
    apiClient.POST("/v1/me/uploads", {
      body: {
        purpose: "price_list",
        filename: file.name,
        content_type: contentTypeOf(file),
        size_bytes: file.size,
      },
    }),
  );
  let offset = 0;
  for (const part of answer.parts) {
    const start = offset;
    offset += part.size_bytes;
    await putPart(part.url, part.headers, file.slice(start, offset), (sent) =>
      onProgress?.(file.size > 0 ? (start + sent) / file.size : 1),
    );
  }
  await dataOf(
    apiClient.POST("/v1/me/uploads/{upload_id}/complete", {
      params: { path: { upload_id: answer.id } },
    }),
  );
  return answer.id;
}

export async function listVendors(): Promise<Supplier[]> {
  const page = await dataOf(apiClient.GET("/v1/catalog/vendors"));
  return page.items.map((item: VendorOut) => ({ id: item.id, name: item.name }));
}

export async function createVendor(name: string): Promise<Supplier> {
  const vendor = await dataOf(apiClient.POST("/v1/catalog/vendors", { body: { name } }));
  return { id: vendor.id, name: vendor.name };
}

/** A supplier with the weight it carries: how many files and offers came from it. */
export interface SupplierStats extends Supplier {
  priceLists: number;
  offers: number;
  lastUploadedAt: string | null;
}

function statsOf(vendor: VendorOut): SupplierStats {
  return {
    id: vendor.id,
    name: vendor.name,
    priceLists: vendor.price_lists,
    offers: vendor.offers,
    lastUploadedAt: vendor.last_uploaded_at,
  };
}

export async function listSupplierStats(): Promise<SupplierStats[]> {
  const page = await dataOf(apiClient.GET("/v1/catalog/vendors"));
  return page.items.map(statsOf);
}

export async function renameVendor(id: string, name: string): Promise<Supplier> {
  const vendor = await dataOf(
    apiClient.PATCH("/v1/catalog/vendors/{vendor_id}", {
      params: { path: { vendor_id: id } },
      body: { name },
    }),
  );
  return { id: vendor.id, name: vendor.name };
}

export async function deleteVendor(id: string): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/catalog/vendors/{vendor_id}", {
      params: { path: { vendor_id: id } },
    }),
  );
}

export async function listPriceLists(): Promise<PriceList[]> {
  const page = await dataOf(apiClient.GET("/v1/catalog/price-lists"));
  return page.items.map(toPriceList);
}

export async function createPriceList(
  vendorId: string,
  kind: PriceListKind,
  uploadId: string,
  comment: string,
): Promise<PriceList> {
  return toPriceList(
    await dataOf(
      apiClient.POST("/v1/catalog/price-lists", {
        body: { vendor_id: vendorId, kind, upload_id: uploadId, comment },
      }),
    ),
  );
}

export async function replacePriceList(id: string, uploadId: string): Promise<PriceList> {
  return toPriceList(
    await dataOf(
      apiClient.PUT("/v1/catalog/price-lists/{price_list_id}/file", {
        params: { path: { price_list_id: id } },
        body: { upload_id: uploadId },
      }),
    ),
  );
}

export async function reassignPriceList(id: string, vendorId: string): Promise<PriceList> {
  return toPriceList(
    await dataOf(
      apiClient.PATCH("/v1/catalog/price-lists/{price_list_id}/vendor", {
        params: { path: { price_list_id: id } },
        body: { vendor_id: vendorId },
      }),
    ),
  );
}

export async function refreshPriceList(id: string): Promise<PriceList> {
  return toPriceList(
    await dataOf(
      apiClient.POST("/v1/catalog/price-lists/{price_list_id}/refresh", {
        params: { path: { price_list_id: id } },
      }),
    ),
  );
}

export async function readPriceList(id: string): Promise<PriceList> {
  const answer = await dataOf(
    apiClient.GET("/v1/catalog/price-lists/{price_list_id}", {
      params: { path: { price_list_id: id } },
    }),
  );
  return toPriceList(answer.price_list);
}

export async function deletePriceList(id: string): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/catalog/price-lists/{price_list_id}", {
      params: { path: { price_list_id: id } },
    }),
  );
}

function toPriceList(row: PriceListOut): PriceList {
  return {
    id: row.id,
    kind: row.kind as PriceListKind,
    file_name: row.file_name,
    file_size: row.file_size,
    supplier_id: row.vendor_id,
    comment: row.comment,
    items_count: row.items_count,
    uploaded_at: row.uploaded_at,
    status: row.status as PriceList["status"],
  };
}
