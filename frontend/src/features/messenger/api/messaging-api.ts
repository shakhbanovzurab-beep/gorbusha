import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type ConversationRow = components["schemas"]["ConversationOut"];
export type ConversationPage = components["schemas"]["ConversationPageOut"];
export type MessageRow = components["schemas"]["ConversationMessageOut"];
export type MessagePage = components["schemas"]["MessagePageOut"];
export type AttachmentLink = components["schemas"]["AttachmentLinkOut"];
export type Ticket = components["schemas"]["TicketOut"];
export type CreateMessageBody = components["schemas"]["MessageCreateIn"];

/** The portal the page is in; the person may hold both accounts. */
export function portalRole(): "store" | "supplier" {
  return window.location.pathname.startsWith("/store") ? "store" : "supplier";
}

const headers = () => ({ "X-Portal-Role": portalRole() }) as const;

export async function currentAccount(): Promise<{ account_id: string }> {
  return dataOf(apiClient.GET("/v1/account", { headers: headers() })) as Promise<{ account_id: string }>;
}

export async function listConversations(): Promise<ConversationPage> {
  return dataOf(apiClient.GET("/v1/conversations", { headers: headers() }));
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

export async function deleteMessages(id: string, ids: string[]): Promise<void> {
  await dataOf(
    apiClient.POST("/v1/conversations/{conversation_id}/messages/delete", {
      headers: headers(),
      params: { path: { conversation_id: id } },
      body: { ids },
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

/** A fresh 15-minute link to a message's file: the one in the history may have lapsed. */
export async function attachmentLink(id: string, messageId: string, attachmentId: string): Promise<AttachmentLink> {
  return dataOf(
    apiClient.GET("/v1/conversations/{conversation_id}/messages/{message_id}/attachments/{attachment_id}/download", {
      headers: headers(),
      params: { path: { conversation_id: id, message_id: messageId, attachment_id: attachmentId } },
    }),
  );
}

/** The text of a voice message or a video note: made on the first request, then kept. */
export async function transcribeMessage(
  id: string,
  messageId: string,
): Promise<{ text: string; language?: string | null }> {
  return dataOf(
    apiClient.POST("/v1/conversations/{conversation_id}/messages/{message_id}/transcript", {
      headers: headers(),
      params: { path: { conversation_id: id, message_id: messageId } },
    }),
  );
}
