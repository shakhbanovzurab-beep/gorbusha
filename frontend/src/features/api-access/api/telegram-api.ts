import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { ApiAccount, PlaygroundResult, TelegramDraft } from "../domain/contract";
import { type RawPlayground, type RawTelegram, telegramOf } from "./mappers";

export const telegramApi = {
  telegram: async (account: ApiAccount) =>
    dataOf<RawTelegram>(
      apiClient.GET("/v1/api-access/{account}/telegram", {
        params: { path: { account } },
      }),
    ).then(telegramOf),

  connectTelegram: async (account: ApiAccount, draft: TelegramDraft) =>
    dataOf<RawTelegram>(
      apiClient.PUT("/v1/api-access/{account}/telegram", {
        params: { path: { account } },
        body: {
          bot_token: draft.botToken,
          chat_id: draft.chatId,
          events: draft.events,
          mode: draft.mode,
        },
      }),
    ).then(telegramOf),

  pauseTelegram: async (account: ApiAccount, paused: boolean) =>
    dataOf<RawTelegram>(
      apiClient.PATCH("/v1/api-access/{account}/telegram", {
        params: { path: { account } },
        body: { paused },
      }),
    ).then(telegramOf),

  disconnectTelegram: async (account: ApiAccount) =>
    dataOf<RawTelegram>(
      apiClient.DELETE("/v1/api-access/{account}/telegram", {
        params: { path: { account } },
      }),
    ).then(telegramOf),

  playground: async (account: ApiAccount, keyId: string, path: string) =>
    dataOf<RawPlayground>(
      apiClient.POST("/v1/api-access/{account}/playground", {
        params: { path: { account } },
        body: { key_id: keyId, path },
      }),
    ).then(
      (row): PlaygroundResult => ({
        status: row.status,
        durationMs: row.duration_ms,
        requestId: row.request_id,
        body: row.body,
      }),
    ),
};
