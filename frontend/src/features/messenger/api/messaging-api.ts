import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import { headers } from "./portal";

export type ConversationRow = components["schemas"]["ConversationOut"];
export type ConversationPage = components["schemas"]["ConversationPageOut"];
export type MessageRow = components["schemas"]["ConversationMessageOut"];
export type MessagePage = components["schemas"]["MessagePageOut"];
export type MessageChanges = components["schemas"]["MessageChangesOut"];
export type Ticket = components["schemas"]["TicketOut"];
export type CreateMessageBody = components["schemas"]["MessageCreateIn"];

export async function currentAccount(): Promise<{ account_id: string }> {
  return dataOf(apiClient.GET("/v1/account", { headers: headers() })) as Promise<{ account_id: string }>;
}

export async function listConversations(cursor?: string): Promise<ConversationPage> {
  return dataOf(apiClient.GET("/v1/conversations", { headers: headers(), params: { query: { cursor } } }));
}

/** The same conversations, narrowed by the server to a name or a message. */
export async function searchConversations(q: string): Promise<ConversationPage> {
  return dataOf(
    apiClient.GET("/v1/conversations", {
      headers: headers(),
      params: { query: { q: q.trim() } },
    }),
  );
}

export async function openConversation(counterpartAccountId: string): Promise<ConversationRow> {
  return dataOf(
    apiClient.POST("/v1/conversations", {
      headers: headers(),
      body: { counterpart_account_id: counterpartAccountId },
    }),
  );
}

export async function readConversation(id: string): Promise<ConversationRow> {
  return dataOf(
    apiClient.GET("/v1/conversations/{conversation_id}", {
      headers: headers(),
      params: { path: { conversation_id: id } },
    }),
  );
}

export async function patchConversation(
  id: string,
  body: { pinned?: boolean; hidden?: boolean },
): Promise<ConversationRow> {
  return dataOf(
    apiClient.PATCH("/v1/conversations/{conversation_id}", {
      headers: headers(),
      params: { path: { conversation_id: id } },
      body,
    }),
  );
}

export async function blockConversation(id: string, blocked: boolean): Promise<ConversationRow> {
  const call = blocked
    ? apiClient.POST("/v1/conversations/{conversation_id}/block", {
        headers: headers(),
        params: { path: { conversation_id: id } },
      })
    : apiClient.DELETE("/v1/conversations/{conversation_id}/block", {
        headers: headers(),
        params: { path: { conversation_id: id } },
      });
  return dataOf(call);
}

export async function listMessages(
  id: string,
  options: { afterSeq?: number; beforeSeq?: number; limit?: number } = {},
): Promise<MessagePage> {
  return dataOf(
    apiClient.GET("/v1/conversations/{conversation_id}/messages", {
      headers: headers(),
      params: {
        path: { conversation_id: id },
        query: {
          after_seq: options.afterSeq,
          before_seq: options.beforeSeq,
          limit: options.limit ?? 50,
        },
      },
    }),
  );
}

/** Что изменилось в беседе после ревизии: новые, исправленные и удалённые сообщения. */
export async function listChanges(id: string, afterRevision: number): Promise<MessageChanges> {
  return dataOf(
    apiClient.GET("/v1/conversations/{conversation_id}/messages/changes", {
      headers: headers(),
      params: { path: { conversation_id: id }, query: { after_revision: afterRevision, limit: 100 } },
    }),
  );
}

export async function listPinned(id: string): Promise<MessageRow[]> {
  return dataOf(
    apiClient.GET("/v1/conversations/{conversation_id}/messages/pins", {
      headers: headers(),
      params: { path: { conversation_id: id } },
    }),
  );
}

export async function sendMessage(id: string, body: CreateMessageBody): Promise<MessageRow> {
  return dataOf(
    apiClient.POST("/v1/conversations/{conversation_id}/messages", {
      headers: headers(),
      params: { path: { conversation_id: id } },
      body,
    }),
  );
}

export async function editMessage(id: string, messageId: string, text: string): Promise<MessageRow> {
  return dataOf(
    apiClient.PATCH("/v1/conversations/{conversation_id}/messages/{message_id}", {
      headers: headers(),
      params: { path: { conversation_id: id, message_id: messageId } },
      body: { text },
    }),
  );
}

export async function deleteMessages(id: string, ids: string[], forEveryone: boolean): Promise<void> {
  await dataOf(
    apiClient.POST("/v1/conversations/{conversation_id}/messages/delete", {
      headers: headers(),
      params: { path: { conversation_id: id } },
      body: { ids, for_everyone: forEveryone },
    }),
  );
}

export async function reactToMessage(id: string, messageId: string, emoji: string): Promise<MessageRow> {
  return dataOf(
    apiClient.POST("/v1/conversations/{conversation_id}/messages/{message_id}/react", {
      headers: headers(),
      params: { path: { conversation_id: id, message_id: messageId } },
      body: { emoji },
    }),
  );
}

export async function pinMessage(id: string, messageId: string): Promise<ConversationRow> {
  return dataOf(
    apiClient.POST("/v1/conversations/{conversation_id}/messages/{message_id}/pin", {
      headers: headers(),
      params: { path: { conversation_id: id, message_id: messageId } },
    }),
  );
}

export async function markRead(id: string, seq: number): Promise<void> {
  await dataOf(
    apiClient.POST("/v1/conversations/{conversation_id}/read", {
      headers: headers(),
      params: { path: { conversation_id: id } },
      body: { seq },
    }),
  );
}

export async function issueTicket(): Promise<string> {
  const answer = await dataOf(apiClient.POST("/v1/ws/tickets", { body: { purpose: "messaging" } }));
  return answer.ticket;
}
