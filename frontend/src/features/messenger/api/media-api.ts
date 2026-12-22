import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import { headers } from "./portal";

export type AttachmentLink = components["schemas"]["AttachmentLinkOut"];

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
