import type { components } from "@/lib/api/generated/schema";

import type { Chat, Message, MessageContent } from "../domain/types";
import { waveformFromBody } from "../domain/waveform";

export type ConversationRow = components["schemas"]["ConversationOut"];
export type MessageRow = components["schemas"]["ConversationMessageOut"];

/** One message as the socket publishes it; the sender tells which side it is. */
export interface SocketMessage {
  id: string;
  client_id: string;
  seq: number;
  sender: { account_id: string; user_id: string; name: string };
  at: string;
  kind: string;
  body: Record<string, unknown>;
  revision: number;
  reply_to: string | null;
  forwarded_from: string | null;
  edited_at: string | null;
  reactions: Record<string, number>;
  /** Кадр один на обе стороны, поэтому своя реакция ищется по человеку. */
  reacted_by: Record<string, string>;
  attachments: {
    id: string;
    name: string;
    content_type: string;
    size_bytes: number;
    image: boolean;
    url: string | null;
  }[];
}

const text = (value: unknown) => (typeof value === "string" ? value : "");
const transcriptOf = (body: Record<string, unknown>) =>
  typeof body.transcript === "string" ? body.transcript : undefined;
const captionOf = (body: Record<string, unknown>) =>
  typeof body.caption === "string" && body.caption !== "" ? body.caption : undefined;
const number = (value: unknown, fallback = 0) =>
  typeof value === "number" && Number.isFinite(value) ? value : fallback;

/** The body of a stored message as the bubble component understands it. */
export function contentOf(row: {
  kind: string;
  body: Record<string, unknown>;
  attachments?: SocketMessage["attachments"];
}): MessageContent {
  const attachment = row.attachments?.[0];
  const url = attachment?.url ?? "";
  const name = attachment?.name ?? "Файл";
  switch (row.kind) {
    case "call":
      return {
        kind: "call",
        media: row.body.media === "video" ? "video" : "audio",
        status: row.body.status === "missed" ? "missed" : row.body.status === "declined" ? "declined" : "ended",
        duration: number(row.body.duration),
      };
    case "location":
      return {
        kind: "location",
        lat: number(row.body.lat),
        lon: number(row.body.lon),
        accuracy: row.body.accuracy === undefined ? undefined : number(row.body.accuracy),
      };
    case "image":
      return { kind: "image", url, name, caption: captionOf(row.body) };
    case "video":
      return { kind: "video", url, name, caption: captionOf(row.body) };
    case "document":
      return { kind: "document", url, name, size: attachment?.size_bytes ?? 0, caption: captionOf(row.body) };
    case "audio":
      return {
        kind: "audio",
        url,
        duration: number(row.body.duration),
        waveform: waveformFromBody(row.body.waveform) ?? undefined,
        transcript: transcriptOf(row.body),
      };
    case "video_note":
      return { kind: "videoNote", url, duration: number(row.body.duration), transcript: transcriptOf(row.body) };
    default:
      return { kind: "text", text: text(row.body.text) };
  }
}

function messageFrom(
  row: {
    id: string;
    client_id: string;
    seq: number;
    at: string;
    kind: string;
    body: Record<string, unknown>;
    revision: number;
    reply_to: string | null;
    forwarded_from: string | null;
    edited_at: string | null;
    reactions: Record<string, number>;
    attachments?: SocketMessage["attachments"];
  },
  from: "me" | "them",
  myReaction: string | null | undefined,
): Message {
  return {
    ...contentOf(row),
    id: row.id,
    clientId: row.client_id,
    seq: row.seq,
    from,
    at: Date.parse(row.at),
    revision: row.revision,
    replyTo: row.reply_to ?? undefined,
    forwardedFrom: row.forwarded_from ?? undefined,
    editedAt: row.edited_at ? Date.parse(row.edited_at) : undefined,
    reactions: row.reactions ?? {},
    myReaction: myReaction ?? undefined,
    attachmentId: row.attachments?.[0]?.id,
  };
}

/** A history row, which already knows which side sent it. */
export function messageOf(row: MessageRow): Message {
  return messageFrom(row, row.from_me ? "me" : "them", row.my_reaction);
}

/** Сообщение из сокета: своё или чужое — по аккаунту, своя реакция — по человеку. */
export function socketMessageOf(row: SocketMessage, me: { accountId: string | null; userId: string | null }): Message {
  const from = row.sender.account_id === me.accountId ? "me" : "them";
  return messageFrom(row, from, me.userId === null ? null : row.reacted_by?.[me.userId]);
}

/** The one-line preview before the history itself is loaded. */
export function previewOf(row: NonNullable<ConversationRow["last_message"]>): Message {
  const base = {
    id: `last-${row.seq}`,
    seq: row.seq,
    from: (row.from_me ? "me" : "them") as "me" | "them",
    at: Date.parse(row.at),
  };
  if (row.kind === "location") return { ...base, kind: "location", lat: 0, lon: 0 };
  if (row.kind === "image") return { ...base, kind: "image", url: "", name: row.text };
  if (row.kind === "video") return { ...base, kind: "video", url: "", name: row.text };
  if (row.kind === "document") return { ...base, kind: "document", url: "", name: row.text || "Документ", size: 0 };
  if (row.kind === "audio") return { ...base, kind: "audio", url: "", duration: 0 };
  if (row.kind === "video_note") return { ...base, kind: "videoNote", url: "", duration: 0 };
  return { ...base, kind: "text", text: row.text };
}

/** A conversation as the list and the pane use it. */
export function conversationOf(row: ConversationRow): Chat {
  return {
    id: row.id,
    accountId: row.counterpart.account_id,
    name: row.counterpart.name,
    phone: row.counterpart.phone,
    avatarUrl: row.counterpart.avatar_url ?? null,
    online: row.counterpart.online,
    unread: row.counterpart.unread,
    pinned: row.counterpart.pinned,
    blocked: row.counterpart.blocked,
    pinnedMessageIds: row.pinned_message_ids,
    pinnedMessages: [],
    messages: [],
    lastMessage: row.last_message ? previewOf(row.last_message) : undefined,
    loaded: false,
    hasOlder: false,
    revision: 0,
    latestRevision: row.revision,
    readSeq: row.read_seq,
    peerReadSeq: row.peer_read_seq,
    peerDeliveredSeq: row.peer_delivered_seq,
    dividerSeq: null,
  };
}

/** The optimistic copy shown before the server answers. */
export function optimisticMessage(content: MessageContent, id: string, clientId: string, at: number): Message {
  return { ...content, id, clientId, from: "me", at };
}
