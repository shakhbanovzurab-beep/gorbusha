import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { StoreExportField } from "../domain/export-fields";

export interface PdfRowDraft {
  sku: string;
  name: string;
  brand: string;
  category: string;
  supplier: string;
  country: string;
  purchase: number;
  markup: number;
  sale: number;
  stock: number | null;
}

export interface PdfExportDraft {
  title: string;
  fields: StoreExportField[];
  rows: PdfRowDraft[];
}

/** The backend renders the PDF with its bundled font and returns the file. */
export async function exportStorePdf(draft: PdfExportDraft): Promise<Blob> {
  return dataOf<Blob>(
    apiClient.POST("/v1/store/export/pdf", {
      body: draft,
      parseAs: "blob",
    }),
  );
}
