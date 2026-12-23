"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { liveDomains } from "@/lib/api/query-domains";

import { type ToolModulesAnswer, toolsApi } from "../api/tools-api";

const KEY = ["account-tools", "store"] as const;

export const isOnDemand = (answer: ToolModulesAnswer | undefined): boolean => answer?.modules.on_demand === true;

/**
 * Трансляция ассортимента поставщиков. В отличие от разделов меню она меняет витрину и цены, поэтому показывается
 * только ответ сервера: без копии в браузере и без молчаливого отказа.
 */
export function useOnDemand() {
  return useQuery({ queryKey: KEY, queryFn: () => toolsApi.get("store"), meta: liveDomains("account") });
}

export function useSetOnDemand() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (enabled: boolean) => toolsApi.saveOnDemand(enabled),
    onSuccess: (answer) => {
      client.setQueryData(KEY, answer);
      // Состав «Моих товаров» сменился целиком: открытый за окном настроек список перечитывается сразу.
      for (const key of ["store-supply", "store-inventory", "store-categories"]) {
        void client.invalidateQueries({ queryKey: [key] });
      }
    },
  });
}
