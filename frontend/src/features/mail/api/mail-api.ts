import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { Flags, MailDetail, MailFolder, MailMessage, SendMail } from "../domain/contract";

const panel = () =>
  ({
    "X-Portal-Role": window.location.pathname.startsWith("/store") ? "store" : "supplier",
  }) as const;

const message = (id: string) => ({ params: { path: { message_id: id } } });

export const mailApi = {
  folders: (): Promise<MailFolder[]> => dataOf(apiClient.GET("/v1/mail/folders", { headers: panel() })),
  sync: (): Promise<{ folders: number; messages: number }> =>
    dataOf(apiClient.POST("/v1/mail/sync", { headers: panel() })),
  messages: (folderId: string | null, query: string): Promise<MailMessage[]> =>
    dataOf(
      apiClient.GET("/v1/mail/messages", {
        headers: panel(),
        params: { query: { folder_id: folderId ?? undefined, q: query || undefined, limit: 50 } },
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
