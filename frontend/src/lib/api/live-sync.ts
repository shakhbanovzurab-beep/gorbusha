import type { QueryClient } from "@tanstack/react-query";

import { startDataChanges } from "@/lib/data-changes";

import { bridgeQueryDomains } from "./query-domains";

/** Лента изменений данных и кеш запросов вместе: вкладки слышат друг друга, запросы — изменения доменов. */
export function startLiveSync(client: QueryClient): () => void {
  const stopFeed = startDataChanges();
  const stopBridge = bridgeQueryDomains(client);
  return () => {
    stopBridge();
    stopFeed();
  };
}
