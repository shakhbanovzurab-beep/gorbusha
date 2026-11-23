import { apiClient } from "@/lib/api/app-client";

import { telegramApi } from "./telegram-api";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type {
  ApiAccount,
  ApiKeyDraft,
  ApiLogsFilter,
  ApiLogsPage,
  ApiOverview,
  CreatedApiKey,
  WebhookDraft,
  WebhookEvent,
} from "../domain/contract";
import {
  type RawCreatedKey,
  type RawDelivery,
  type RawKey,
  type RawLogPage,
  type RawOverview,
  type RawPlayground,
  type RawTelegram,
  type RawWebhook,
  deliveryOf,
  keyOf,
  logOf,
  mile,
  telegramOf,
  webhookOf,
} from "./mappers";

const logsQuery = (filter: ApiLogsFilter) => {
  const params: Record<string, string> = {};
  if (filter.keyId) params.key_id = filter.keyId;
  if (filter.status !== "all") params.status = filter.status;
  if (filter.search.trim()) params.q = filter.search.trim();
  return params;
};

/**
 * The real API-access settings: keys, journal, webhooks, Telegram and the playground.
 * The server resolves the account from `{account}` and the signed-in person's memberships,
 * and refuses a path that is not an account they may manage.
 */
export const apiAccessApi = {
  overview: async (account: ApiAccount) =>
    dataOf<RawOverview>(
      apiClient.GET("/v1/api-access/{account}/overview", {
        params: { path: { account } },
      }),
    ).then(
      (row): ApiOverview => ({
        activeKeys: row.active_keys,
        requests24h: row.requests_24h,
        errors24h: row.errors_24h,
        webhookEndpoints: row.webhook_endpoints,
        telegramConnected: row.telegram_connected,
        lastRequestAt: mile(row.last_request_at),
        hourly: row.hourly,
      }),
    ),

  listKeys: async (account: ApiAccount) =>
    dataOf<RawKey[]>(apiClient.GET("/v1/api-access/{account}/keys", { params: { path: { account } } })).then((rows) =>
      rows.map(keyOf),
    ),

  createKey: async (account: ApiAccount, draft: ApiKeyDraft) =>
    dataOf<RawCreatedKey>(
      apiClient.POST("/v1/api-access/{account}/keys", {
        params: { path: { account } },
        body: {
          name: draft.name,
          scopes: draft.scopes,
          environment: draft.environment,
          expires_in_days: draft.expiresInDays,
          rate_limit_per_minute: draft.rateLimitPerMinute,
        },
      }),
    ).then((row): CreatedApiKey => ({ ...keyOf(row), secret: row.secret })),

  updateKey: async (account: ApiAccount, id: string, draft: Partial<ApiKeyDraft>) =>
    dataOf<RawKey>(
      apiClient.PATCH("/v1/api-access/{account}/keys/{key_id}", {
        params: { path: { account, key_id: id } },
        body: {
          ...(draft.name === undefined ? {} : { name: draft.name }),
          ...(draft.scopes === undefined ? {} : { scopes: draft.scopes }),
          ...(draft.rateLimitPerMinute === undefined ? {} : { rate_limit_per_minute: draft.rateLimitPerMinute }),
          ...(draft.expiresInDays === undefined ? {} : { expires_in_days: draft.expiresInDays }),
        },
      }),
    ).then(keyOf),

  revokeKey: async (account: ApiAccount, id: string) =>
    dataOf<RawKey>(
      apiClient.POST("/v1/api-access/{account}/keys/{key_id}/revoke", {
        params: { path: { account, key_id: id } },
      }),
    ).then(keyOf),

  deleteKey: async (account: ApiAccount, id: string) => {
    await dataOf(
      apiClient.DELETE("/v1/api-access/{account}/keys/{key_id}", {
        params: { path: { account, key_id: id } },
      }),
    );
  },

  logs: async (account: ApiAccount, filter: ApiLogsFilter) =>
    dataOf<RawLogPage>(
      apiClient.GET("/v1/api-access/{account}/logs", {
        params: { path: { account }, query: logsQuery(filter) },
      }),
    ).then(
      (row): ApiLogsPage => ({
        items: row.items.map(logOf),
        totals: row.totals,
      }),
    ),

  listWebhooks: async (account: ApiAccount) =>
    dataOf<RawWebhook[]>(
      apiClient.GET("/v1/api-access/{account}/webhooks", {
        params: { path: { account } },
      }),
    ).then((rows) => rows.map(webhookOf)),

  createWebhook: async (account: ApiAccount, draft: WebhookDraft) =>
    dataOf<RawWebhook>(
      apiClient.POST("/v1/api-access/{account}/webhooks", {
        params: { path: { account } },
        body: { url: draft.url, description: draft.description, events: draft.events },
      }),
    ).then(webhookOf),

  updateWebhook: async (account: ApiAccount, id: string, patch: { enabled?: boolean; events?: WebhookEvent[] }) =>
    dataOf<RawWebhook>(
      apiClient.PATCH("/v1/api-access/{account}/webhooks/{endpoint_id}", {
        params: { path: { account, endpoint_id: id } },
        body: patch,
      }),
    ).then(webhookOf),

  deleteWebhook: async (account: ApiAccount, id: string) => {
    await dataOf(
      apiClient.DELETE("/v1/api-access/{account}/webhooks/{endpoint_id}", {
        params: { path: { account, endpoint_id: id } },
      }),
    );
  },

  testWebhook: async (account: ApiAccount, id: string) =>
    dataOf<RawDelivery>(
      apiClient.POST("/v1/api-access/{account}/webhooks/{endpoint_id}/test", {
        params: { path: { account, endpoint_id: id } },
      }),
    ).then(deliveryOf),

  deliveries: async (account: ApiAccount, id: string) =>
    dataOf<RawDelivery[]>(
      apiClient.GET("/v1/api-access/{account}/webhooks/{endpoint_id}/deliveries", {
        params: { path: { account, endpoint_id: id } },
      }),
    ).then((rows) => rows.map(deliveryOf)),

  ...telegramApi,
};
