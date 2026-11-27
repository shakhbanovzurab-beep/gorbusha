import { useInfiniteQuery } from "@tanstack/react-query";

import { listStores } from "../api/stores-api";
import type { StoreStatus } from "../domain/store";

/** The platform's stores, newest query first; the next page follows the server cursor. */
export function useStoreDirectory(query: string, status: StoreStatus | null) {
  const result = useInfiniteQuery({
    queryKey: ["stores", "directory", query, status],
    queryFn: ({ pageParam }) => listStores(pageParam, query, status),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor,
    refetchOnWindowFocus: true,
  });
  const stores = result.data?.pages.flatMap((page) => page.items) ?? [];
  return { ...result, stores };
}
