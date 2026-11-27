import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { StoreDirectoryPage } from "../domain/directory";
import type { StoreStatus } from "../domain/store";

const PAGE_SIZE = 50;

/** One page of the platform's stores, filtered by the search and the status facet. */
export async function listStores(
  cursor: string | null,
  query: string,
  status: StoreStatus | null,
): Promise<StoreDirectoryPage> {
  const page = await dataOf(
    apiClient.GET("/v1/stores", {
      params: {
        query: {
          cursor,
          limit: PAGE_SIZE,
          query: query.trim() || undefined,
          status: status ?? undefined,
        },
      },
    }),
  );
  return page as StoreDirectoryPage;
}
