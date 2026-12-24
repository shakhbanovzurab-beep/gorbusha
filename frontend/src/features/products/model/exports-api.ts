import type { CatalogFilters, CatalogSort } from "@/features/prices/domain/catalog-view";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import { filtersForApi } from "./views-api";

export type ExportFormat = "xlsx" | "csv" | "md";
export type ExportScope = "all" | "filtered" | "selected";

type ExportOut = components["schemas"]["ExportOut"];

export interface ExportJob {
  id: string;
  state: string;
  format: string;
  downloadUrl: string | null;
  sizeBytes: number | null;
  expiresAt: string | null;
  errorCode: string | null;
}

const POLL_INTERVAL_MS = 900;
const POLL_ATTEMPTS = 60;

function jobOf(row: ExportOut): ExportJob {
  return {
    id: row.export_id,
    state: row.state,
    format: row.format,
    downloadUrl: row.download_url,
    sizeBytes: row.size_bytes,
    expiresAt: row.expires_at,
    errorCode: row.error_code,
  };
}

export async function createCatalogExport(input: {
  format: ExportFormat;
  scope: ExportScope;
  fields: string[];
  /** The products of the chosen positions, and those positions themselves. */
  keys: string[];
  offers: string[];
  filters: CatalogFilters;
  sort: CatalogSort;
}): Promise<ExportJob> {
  return jobOf(
    await dataOf(
      apiClient.POST("/v1/catalog/exports", {
        body: {
          format: input.format,
          scope: input.scope,
          fields: input.fields,
          keys: input.scope === "selected" ? input.keys : [],
          offers: input.scope === "selected" ? input.offers : [],
          filters: input.scope === "filtered" ? filtersForApi(input.filters, input.sort) : {},
        },
      }),
    ),
  );
}

export async function readCatalogExport(id: string): Promise<ExportJob> {
  return jobOf(
    await dataOf(
      apiClient.GET("/v1/catalog/exports/{export_id}", {
        params: { path: { export_id: id } },
      }),
    ),
  );
}

const wait = () => new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS));

export async function waitForCatalogExport(id: string): Promise<ExportJob> {
  for (let attempt = 0; attempt < POLL_ATTEMPTS; attempt += 1) {
    const job = await readCatalogExport(id);
    if (job.state === "ready") return job;
    if (job.state === "failed") throw new Error(job.errorCode ?? "export_failed");
    await wait();
  }
  throw new Error("export_timeout");
}

export function openExport(job: ExportJob): void {
  if (!job.downloadUrl) throw new Error("export_link_missing");
  const link = document.createElement("a");
  link.href = job.downloadUrl;
  link.rel = "noopener noreferrer";
  link.target = "_blank";
  document.body.appendChild(link);
  link.click();
  link.remove();
}
