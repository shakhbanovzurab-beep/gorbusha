import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type {
  Flags,
  Mailbox,
  MailDetail,
  MailFolder,
  MailInsight,
  MailInsightSummary,
  MailMessage,
  SendMail,
} from "../domain/api-contract";

const panel = () =>
  ({
    "X-Portal-Role": window.location.pathname.startsWith("/store") ? "store" : "supplier",
  }) as const;

const message = (id: string) => ({ params: { path: { message_id: id } } });

export const mailApi = {
  mailbox: (): Promise<Mailbox> => dataOf(apiClient.GET("/v1/mail/mailbox", { headers: panel() })),
  ensureMailbox: (): Promise<Mailbox> => dataOf(apiClient.POST("/v1/mail/mailbox", { headers: panel() })),
  folders: (): Promise<MailFolder[]> => dataOf(apiClient.GET("/v1/mail/folders", { headers: panel() })),
  sync: (): Promise<{ folders: number; messages: number }> =>
    dataOf(apiClient.POST("/v1/mail/sync", { headers: panel() })),
  messages: (folderId: string | null, query: string, limit = 50): Promise<MailMessage[]> =>
    dataOf(
      apiClient.GET("/v1/mail/messages", {
        headers: panel(),
        params: { query: { folder_id: folderId ?? undefined, q: query || undefined, limit } },
      }),
    ),
  message: (id: string): Promise<MailDetail> =>
    dataOf(apiClient.GET("/v1/mail/messages/{message_id}", { headers: panel(), ...message(id) })),
  flags: (id: string, flags: Flags): Promise<MailMessage> =>
    dataOf(
      apiClient.PATCH("/v1/mail/messages/{message_id}", {
        headers: panel(),
        ...message(id),
        body: flags,
      }),
    ),
  attachment: (id: string): Promise<{ url: string; filename: string; content_type: string }> =>
    dataOf(
      apiClient.GET("/v1/mail/attachments/{attachment_id}", {
        headers: panel(),
        params: { path: { attachment_id: id } },
      }),
    ),
  insights: (folderId: string | null): Promise<MailInsightSummary[]> =>
    dataOf(
      apiClient.GET("/v1/mail/insights", {
        headers: panel(),
        params: { query: { folder_id: folderId ?? undefined } },
      }),
    ),
  insight: (id: string): Promise<MailInsight> =>
    dataOf(
      apiClient.GET("/v1/mail/messages/{message_id}/insight", {
        headers: panel(),
        ...message(id),
      }),
    ),
  move: (id: string, folderId: string): Promise<MailMessage> =>
    dataOf(
      apiClient.POST("/v1/mail/messages/{message_id}/move", {
        headers: panel(),
        ...message(id),
        body: { folder_id: folderId },
      }),
    ),
  send: (body: SendMail): Promise<{ status: string }> =>
    dataOf(apiClient.POST("/v1/mail/send", { headers: panel(), body: body })),
};
