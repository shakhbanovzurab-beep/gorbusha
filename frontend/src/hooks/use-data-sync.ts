"use client";

import { useEffect } from "react";

import { useQueryClient } from "@tanstack/react-query";

import { startLiveSyncLater } from "@/lib/api/live-sync-loader";

/** Включает ленту изменений данных для всех страниц: вкладки слышат друг друга, кеш запросов — изменения доменов. */
export function useDataSync() {
  const client = useQueryClient();
  useEffect(() => startLiveSyncLater(client), [client]);
}
