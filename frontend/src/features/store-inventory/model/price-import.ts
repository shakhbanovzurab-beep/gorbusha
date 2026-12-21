import { uploadPriceList } from "@/features/prices/api/prices-api";

import { importProducts, importStatus, type StoreImportOut } from "../api/products-api";
import { importFailure, POLL_INTERVAL_MS, POLL_LIMIT_MS } from "../domain/import-job";

export type ImportMode = "merge" | "replace";

export interface ProductImportSummary {
  created: number;
  updated: number;
  removed: number;
  skipped: number;
  problems: { sheet: string; row: number; code: string }[];
}

export async function importPriceList(file: File, mode: ImportMode = "merge"): Promise<ProductImportSummary> {
  const uploadId = await uploadPriceList(file);
  const started = await importProducts(uploadId, mode === "replace");
  const result = await finished(started);
  if (result.status === "failed") throw new Error(importFailure(result.error));
  return {
    created: result.created,
    updated: result.updated,
    removed: result.removed,
    skipped: result.skipped,
    problems: result.problems,
  };
}

/** Ждёт конца фонового импорта: файл читается на сервере, иногда с моделью. */
async function finished(job: StoreImportOut): Promise<StoreImportOut> {
  const deadline = Date.now() + POLL_LIMIT_MS;
  let current = job;
  while (current.status === "processing") {
    if (Date.now() > deadline) throw new Error("Импорт идёт дольше обычного — обновите страницу позже.");
    await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS));
    current = await importStatus(current.id);
  }
  return current;
}
