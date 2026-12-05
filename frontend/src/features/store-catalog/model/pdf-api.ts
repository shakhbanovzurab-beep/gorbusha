import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

export interface PdfRowDraft {
  name: string;
  brand: string;
  supplier: string;
  country: string;
  purchase: number;
  markup: number;
  sale: number;
  stock: number | null;
  sku: string;
}

export interface PdfExportDraft {
  title: string;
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
