import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { ApiAccount } from "../domain/contract";
import type { ShopBotSettingsDraft } from "../domain/shop-bot";
import { shopBotApi } from "../api/shop-bot-api";

const root = (account: ApiAccount) => ["shop-bot", account] as const;
const settingsKey = (account: ApiAccount) => [...root(account), "settings"] as const;
const ordersKey = (account: ApiAccount, status: string) =>
  [...root(account), "orders", status] as const;

export function useShopBotSettings(account: ApiAccount) {
  return useQuery({
    queryKey: settingsKey(account),
    queryFn: () => shopBotApi.settings(account),
  });
}

export function useShopBotOrders(account: ApiAccount, status: string) {
  return useQuery({
    queryKey: ordersKey(account, status),
    queryFn: () => shopBotApi.orders(account, status === "all" ? undefined : status),
  });
}

export function useShopBotActions(
  account: ApiAccount,
  onError: (error: unknown) => void,
) {
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: (draft: ShopBotSettingsDraft) => shopBotApi.save(account, draft),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: settingsKey(account) });
    },
    onError,
  });
  const changeStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      shopBotApi.changeStatus(account, id, status),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: [...root(account), "orders"] });
    },
    onError,
  });
  return { save, changeStatus };
}
