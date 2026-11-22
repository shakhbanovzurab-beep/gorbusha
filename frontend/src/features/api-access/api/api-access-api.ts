import { apiRequest, jsonBody } from "@/lib/api/request";

import type {
  ApiAccount,
  ApiKey,
  ApiKeyDraft,
  ApiLogsFilter,
  ApiLogsPage,
  ApiOverview,
  CreatedApiKey,
  PlaygroundResult,
  TelegramConnection,
  TelegramDraft,
  WebhookDelivery,
  WebhookDraft,
  WebhookEndpoint,
} from "../domain/contract";

const base = (account: ApiAccount) => `/api/api-access/${account}`;
const at = (account: ApiAccount, path: string, id: string) => `${base(account)}${path}/${encodeURIComponent(id)}`;

const logsQuery = (filter: ApiLogsFilter) => {
  const params = new URLSearchParams();
  if (filter.keyId) params.set("key_id", filter.keyId);
  if (filter.status !== "all") params.set("status", filter.status);
  const search = filter.search.trim();
  if (search) params.set("q", search);
  const query = params.toString();
  return query ? `?${query}` : "";
};

/**
 * API-ключи, вебхуки, Telegram и журнал. Аккаунт (поставщик или магазин) передаётся в пути: сервер обязан
 * проверить, что вызывающий человек действует именно за этот аккаунт, прежде чем вернуть данные.
 */
export const apiAccessApi = {
  overview: (account: ApiAccount) => apiRequest<ApiOverview>(`${base(account)}/overview`),

  listKeys: (account: ApiAccount) => apiRequest<ApiKey[]>(`${base(account)}/keys`),
  createKey: (account: ApiAccount, draft: ApiKeyDraft) =>
    apiRequest<CreatedApiKey>(`${base(account)}/keys`, jsonBody("POST", draft)),
  updateKey: (account: ApiAccount, id: string, draft: Partial<ApiKeyDraft>) =>
    apiRequest<ApiKey>(at(account, "/keys", id), jsonBody("PATCH", draft)),
  revokeKey: (account: ApiAccount, id: string) =>
    apiRequest<ApiKey>(`${base(account)}/keys/${encodeURIComponent(id)}/revoke`, { method: "POST" }),
  deleteKey: (account: ApiAccount, id: string) => apiRequest<void>(at(account, "/keys", id), { method: "DELETE" }),

  logs: (account: ApiAccount, filter: ApiLogsFilter) =>
    apiRequest<ApiLogsPage>(`${base(account)}/logs${logsQuery(filter)}`),

  listWebhooks: (account: ApiAccount) => apiRequest<WebhookEndpoint[]>(`${base(account)}/webhooks`),
  createWebhook: (account: ApiAccount, draft: WebhookDraft) =>
    apiRequest<WebhookEndpoint>(`${base(account)}/webhooks`, jsonBody("POST", draft)),
  updateWebhook: (account: ApiAccount, id: string, patch: { enabled?: boolean; events?: string[] }) =>
    apiRequest<WebhookEndpoint>(at(account, "/webhooks", id), jsonBody("PATCH", patch)),
  deleteWebhook: (account: ApiAccount, id: string) =>
    apiRequest<void>(at(account, "/webhooks", id), { method: "DELETE" }),
  testWebhook: (account: ApiAccount, id: string) =>
    apiRequest<WebhookDelivery>(`${base(account)}/webhooks/${encodeURIComponent(id)}/test`, { method: "POST" }),
  deliveries: (account: ApiAccount, id: string) =>
    apiRequest<WebhookDelivery[]>(`${base(account)}/webhooks/${encodeURIComponent(id)}/deliveries`),

  telegram: (account: ApiAccount) => apiRequest<TelegramConnection>(`${base(account)}/telegram`),
  connectTelegram: (account: ApiAccount, draft: TelegramDraft) =>
    apiRequest<TelegramConnection>(`${base(account)}/telegram`, jsonBody("PUT", draft)),
  pauseTelegram: (account: ApiAccount, paused: boolean) =>
    apiRequest<TelegramConnection>(`${base(account)}/telegram`, jsonBody("PATCH", { paused })),
  disconnectTelegram: (account: ApiAccount) =>
    apiRequest<TelegramConnection>(`${base(account)}/telegram`, { method: "DELETE" }),

  /** Пробный вызов от имени одного из ключей: ответ и запись в журнале — как у внешнего сервиса. */
  playground: (account: ApiAccount, keyId: string, path: string) =>
    apiRequest<PlaygroundResult>(`${base(account)}/playground`, jsonBody("POST", { keyId, path })),
};
