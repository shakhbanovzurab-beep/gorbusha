import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

export type CatalogPdfField =
  | "sku"
  | "name"
  | "brand"
  | "category"
  | "country"
  | "price"
  | "offers_count"
  | "stock"
  | "currency"
  | "updated_at";

export interface CatalogPdfRowDraft {
  sku: string;
  name: string;
  brand: string;
  category: string;
  country: string;
  purchase: number;
  offers_count: number;
  stock: number | null;
  currency: string;
  updated_at: string;
}

export interface CatalogPdfExportDraft {
  title: string;
  fields: CatalogPdfField[];
  rows: CatalogPdfRowDraft[];
}

/** The backend renders the supplier catalogue with its bundled font. */
export async function exportCatalogPdf(draft: CatalogPdfExportDraft): Promise<Blob> {
  return dataOf<Blob>(
    apiClient.POST("/v1/catalog/export/pdf", {
      body: draft,
      parseAs: "blob",
    }),
  );
}
