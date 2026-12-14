export type MessageFrom = "me" | "them";

/** What a message carries; every kind is sent and rendered by the messenger. */
export type MessageContent =
  | { kind: "text"; text: string }
  | { kind: "image"; url: string; name: string; uploadId?: string; pending?: File }
  | { kind: "video"; url: string; name: string; uploadId?: string; pending?: File }
  | { kind: "document"; url: string; name: string; size: number; uploadId?: string; pending?: File }
  // `pending` — the bytes of a file or a recording that is already on screen and still
  // uploading: the bubble shows at once, the upload goes on in the background.
  | {
      kind: "audio";
      url: string;
      duration: number;
      uploadId?: string;
      pending?: File;
      waveform?: number[];
      transcript?: string;
    }
  | { kind: "videoNote"; url: string; duration: number; uploadId?: string; pending?: File; transcript?: string }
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
  /** The recording is on screen and its bytes are still uploading: 0..1. */
  uploading?: boolean;
  uploadProgress?: number;
  /** The send did not go through; the bubble stays with «retry» and «delete». */
  failed?: boolean;
  /** The stored file of a media message, for a fresh link when the signed one has lapsed. */
  attachmentId?: string;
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
  avatarUrl?: string | null;
  online: boolean;
  unread: number;
  pinned: boolean;
  blocked: boolean;
  pinnedMessageId?: string | null;
  /** The ordered pinned messages; the first is the legacy single pin. */
  pinnedMessageIds: string[];
  /** Their loaded copies, so the strip can show them before the history reaches them. */
  pinnedMessages: Message[];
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
