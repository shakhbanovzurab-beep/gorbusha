import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { StoreDirectoryPage } from "../domain/directory";
import type { StoreStatus } from "../domain/store";

const PAGE_SIZE = 50;
const SUPPLIER = { "X-Portal-Role": "supplier" } as const;

/** One page of the platform's stores, filtered by the search and the status facet. */
export async function listStores(
  cursor: string | null,
  query: string,
  status: StoreStatus | null,
): Promise<StoreDirectoryPage> {
  const page = await dataOf(
    apiClient.GET("/v1/stores", {
      headers: SUPPLIER,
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
  return {
    items: page.items.map((item) => ({
      id: item.id,
      name: item.name,
      city: item.city,
      phone: item.phone,
      profile: item.profile,
      address: item.address,
      contact_name: item.contact_name,
      telegram_username: item.telegram_username,
      status: item.status as StoreStatus,
      registered_at: item.registered_at,
      avatar_url: item.avatar_url ?? null,
    })),
    next_cursor: page.next_cursor ?? null,
  };
}
