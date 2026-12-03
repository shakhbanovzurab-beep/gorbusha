import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";


import type { ApiAccount } from "../domain/contract";
import type {
  ShopBotSettings,
  ShopBotSettingsDraft,
} from "../domain/shop-bot";

type RawSettings = components["schemas"]["SettingsOut"];


const headers = (account: ApiAccount) => ({ "X-Portal-Role": account }) as const;

const settingsOf = (row: RawSettings): ShopBotSettings => ({
  enabled: row.enabled,
  title: row.title,
  description: row.description,
  managerChatId: row.manager_chat_id,
  contactPhone: row.contact_phone,
  paymentTerms: row.payment_terms,
  deliveryTerms: row.delivery_terms,
});


export const shopBotApi = {
  settings: async (account: ApiAccount) =>
    dataOf<RawSettings>(apiClient.GET("/v1/shop-bot", { headers: headers(account) })).then(
      settingsOf,
    ),

  save: async (account: ApiAccount, draft: ShopBotSettingsDraft) =>
    dataOf<RawSettings>(
      apiClient.PATCH("/v1/shop-bot", { headers: headers(account), body: draft }),
    ).then(settingsOf),
};
