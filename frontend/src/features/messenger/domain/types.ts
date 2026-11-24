export type MessageFrom = "me" | "them";

/** What a message carries; every kind is sent and rendered by the messenger. */
export type MessageContent =
  | { kind: "text"; text: string }
  | { kind: "image"; url: string; name: string; uploadId?: string }
  | { kind: "video"; url: string; name: string; uploadId?: string }
  | { kind: "document"; url: string; name: string; size: number; uploadId?: string }
  | { kind: "audio"; url: string; duration: number; uploadId?: string }
  | { kind: "videoNote"; url: string; duration: number; uploadId?: string }
  | { kind: "location"; lat: number; lon: number; accuracy?: number }
  | { kind: "call"; media: "audio" | "video"; status: "ended" | "missed" | "declined"; duration: number };

export type Message = MessageContent & {
  id: string;
  clientId?: string;
  seq?: number;
  from: MessageFrom;
  at: number;
  /** Outgoing messages start unread (one check) and become read (two checks). */
  read?: boolean;
  replyTo?: string;
  forwardedFrom?: string;
  editedAt?: number;
  reactions?: Record<string, number>;
  myReaction?: string;
};

/** One conversation with a shop. */
export interface Chat {
  id: string;
  /** The counterpart account of a direct conversation. */
  accountId: string;
  name: string;
  phone: string;
  online: boolean;
  unread: number;
  pinned: boolean;
  blocked: boolean;
  pinnedMessageId?: string | null;
  messages: Message[];
  /** The last line before the history of this conversation has loaded. */
  lastMessage?: Message;
}

/** A photo or a video opened in the full-screen viewer. */
export interface MediaItem {
  kind: "image" | "video";
  url: string;
  name: string;
}
