"use client";

import { useEffect } from "react";

import { useQueryClient } from "@tanstack/react-query";

import { bridgeQueryDomains } from "@/lib/api/query-domains";
import { startDataChanges } from "@/lib/data-changes";

/** Включает ленту изменений данных для всех страниц: вкладки слышат друг друга, кеш запросов — изменения доменов. */
export function useDataSync() {
  const client = useQueryClient();
  useEffect(() => {
    const stopFeed = startDataChanges();
    const stopBridge = bridgeQueryDomains(client);
    return () => {
      stopBridge();
      stopFeed();
    };
  }, [client]);
}
