"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { NO_MARKUP, type StoreMarkup } from "../domain/markup";
import { type StoreMarkupDraft, storeMarkupApi } from "./markup-api";

const KEY = ["store", "markup"] as const;

/** The store's markup, shared by the catalogue, the export and the Telegram showcase. */
export function useStoreMarkup() {
  return useQuery<StoreMarkup>({
    queryKey: KEY,
    queryFn: storeMarkupApi.get,
    staleTime: 60_000,
    placeholderData: NO_MARKUP,
  });
}

export function useSaveStoreMarkup() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (draft: StoreMarkupDraft) => storeMarkupApi.set(draft),
    onSuccess: (saved) => {
      client.setQueryData(KEY, saved);
      void client.invalidateQueries({ queryKey: KEY });
      void client.invalidateQueries({ queryKey: ["store-inventory"] });
    },
  });
}
