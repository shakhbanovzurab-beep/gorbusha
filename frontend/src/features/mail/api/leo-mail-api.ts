import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { AttentionAction, ReplyMode, RewriteTask } from "../domain/types";
import { portalRole } from "./mail-api";

const headers = () => ({ "X-Portal-Role": portalRole() }) as const;
const path = (message_id: string) => ({ params: { path: { message_id } }, headers: headers() });

export const leoMailApi = {
  waiting: () => dataOf(apiClient.GET("/v1/mail/waiting", { headers: headers() })),
  reading: (id: string) => dataOf(apiClient.GET("/v1/mail/messages/{message_id}/reading", path(id))),
  readNow: (id: string) => dataOf(apiClient.POST("/v1/mail/messages/{message_id}/reading", path(id))),
  attention: (id: string, action: AttentionAction, until?: string) =>
    dataOf(
      apiClient.POST("/v1/mail/messages/{message_id}/attention", {
        ...path(id),
        body: { action, until: until ?? null },
      }),
    ),
  reply: (id: string, mode: ReplyMode, language?: string) =>
    dataOf(
      apiClient.POST("/v1/mail/messages/{message_id}/reply", {
        ...path(id),
        body: { mode, language: language ?? null },
      }),
    ),
  rewrite: (text: string, task: RewriteTask, language?: string) =>
    dataOf(
      apiClient.POST("/v1/mail/assist/rewrite", {
        headers: headers(),
        body: { text, task, language: language ?? null },
      }),
    ),
  thread: (id: string) => dataOf(apiClient.POST("/v1/mail/messages/{message_id}/analysis", path(id))),
  document: (attachment_id: string) =>
    dataOf(
      apiClient.POST("/v1/mail/attachments/{attachment_id}/analysis", {
        headers: headers(),
        params: { path: { attachment_id } },
      }),
    ),
  ask: (question: string) => dataOf(apiClient.POST("/v1/mail/ask", { headers: headers(), body: { question } })),
};
