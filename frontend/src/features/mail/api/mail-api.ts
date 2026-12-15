import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { MailFilters, MailView } from "../domain/types";

/** Кабинет поставщика и магазина — разные аккаунты одного человека: почта берёт тот, где он сейчас. */
export const portalRole = () => (window.location.pathname.startsWith("/store") ? "store" : "supplier");
const headers = () => ({ "X-Portal-Role": portalRole() }) as const;
const path = (message_id: string) => ({ params: { path: { message_id } }, headers: headers() });

export type ListQuery = MailFilters & {
  view: MailView;
  folder_id?: string;
  label_id?: string;
  threads?: boolean;
  cursor?: string;
  limit?: number;
};

export const mailApi = {
  mailbox: () => dataOf(apiClient.GET("/v1/mail/mailbox", { headers: headers() })),
  ensureMailbox: () => dataOf(apiClient.POST("/v1/mail/mailbox", { headers: headers() })),
  retryMailbox: () => dataOf(apiClient.POST("/v1/mail/mailbox/retry", { headers: headers() })),
  folders: () => dataOf(apiClient.GET("/v1/mail/folders", { headers: headers() })),
  labels: () => dataOf(apiClient.GET("/v1/mail/labels", { headers: headers() })),
  counts: () => dataOf(apiClient.GET("/v1/mail/counts", { headers: headers() })),
  sync: () => dataOf(apiClient.POST("/v1/mail/sync", { headers: headers() })),
  list: (query: ListQuery) => dataOf(apiClient.GET("/v1/mail/messages", { headers: headers(), params: { query } })),
  /** Поиск по всей почте для общего поиска кабинета. */
  search: (q: string, limit: number) => mailApi.list({ view: "all", q, limit }).then((page) => page.items),
  message: (id: string) => dataOf(apiClient.GET("/v1/mail/messages/{message_id}", path(id))),
  thread: (id: string) => dataOf(apiClient.GET("/v1/mail/messages/{message_id}/thread", path(id))),
  flags: (ids: string[], flags: { seen?: boolean; starred?: boolean }) =>
    dataOf(apiClient.POST("/v1/mail/messages/flags", { headers: headers(), body: { ids, ...flags } })),
  move: (ids: string[], folder_id: string) =>
    dataOf(apiClient.POST("/v1/mail/messages/move", { headers: headers(), body: { ids, folder_id } })),
  remove: (ids: string[]) => dataOf(apiClient.POST("/v1/mail/messages/delete", { headers: headers(), body: { ids } })),
  label: (label_id: string, ids: string[], on: boolean) =>
    dataOf(
      apiClient.POST("/v1/mail/messages/labels/{label_id}", {
        headers: headers(),
        params: { path: { label_id } },
        body: { ids, on },
      }),
    ),
  readFolder: (folder_id: string) =>
    dataOf(
      apiClient.POST("/v1/mail/folders/{folder_id}/read", { headers: headers(), params: { path: { folder_id } } }),
    ),
  attachment: (attachment_id: string, inline = false) =>
    dataOf(
      apiClient.GET("/v1/mail/attachments/{attachment_id}", {
        headers: headers(),
        params: { path: { attachment_id }, query: { inline } },
      }),
    ),
};
