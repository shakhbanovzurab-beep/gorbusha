import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type {
  CannedRepliesResponse,
  ConversationDetail,
  ConversationsResponse,
  SendMessageRequest,
  StatusFilter,
  UpdateConversationRequest,
} from "../domain/contract";

type Detail = components["schemas"]["SupportConversationDetailOut"];

const detailOf = (row: Detail): ConversationDetail => row as unknown as ConversationDetail;

const messageForm = (message: SendMessageRequest) => {
  const form = new FormData();
  form.append("body", message.body);
  form.append("internal", String(message.kind === "note"));
  for (const file of message.files) form.append("files", file);
  return form;
};

export const supportApi = {
  list: async (status: StatusFilter, mine: boolean, query = "") =>
    dataOf(
      apiClient.GET("/v1/admin/support/conversations", {
        params: { query: { status, mine, ...(query.trim() ? { q: query.trim() } : {}) } },
      }),
    ) as unknown as Promise<ConversationsResponse>,
  get: async (id: string) =>
    detailOf(
      await dataOf(
        apiClient.GET("/v1/admin/support/conversations/{ticket_id}", {
          params: { path: { ticket_id: id } },
        }),
      ),
    ),
  send: async (id: string, message: SendMessageRequest) =>
    detailOf(
      await dataOf(
        apiClient.POST("/v1/admin/support/conversations/{ticket_id}/messages", {
          params: { path: { ticket_id: id } },
          body: messageForm(message) as never,
        }),
      ),
    ),
  update: async (id: string, patch: UpdateConversationRequest) =>
    detailOf(
      await dataOf(
        apiClient.PATCH("/v1/admin/support/conversations/{ticket_id}", {
          params: { path: { ticket_id: id } },
          body: patch,
        }),
      ),
    ),
  cannedReplies: async () =>
    dataOf(apiClient.GET("/v1/admin/support/canned-replies")) as unknown as Promise<CannedRepliesResponse>,
};
