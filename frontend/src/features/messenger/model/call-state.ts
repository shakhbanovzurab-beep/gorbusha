import type { CallMedia } from "./call-peer";

export type CallStatus = "idle" | "outgoing" | "incoming" | "connecting" | "active";

export interface CallStore {
  status: CallStatus;
  callId: string | null;
  conversationId: string | null;
  peerName: string;
  media: CallMedia;
  localStream: MediaStream | null;
  remoteStream: MediaStream | null;
  muted: boolean;
  cameraOn: boolean;
  startedAt: number | null;
  start: (chat: import("../domain/types").Chat, media: CallMedia) => Promise<void>;
  accept: () => Promise<void>;
  decline: () => void;
  hangup: () => void;
  toggleMute: () => void;
  toggleCamera: () => void;
}

export const IDLE = {
  status: "idle" as const,
  callId: null,
  conversationId: null,
  peerName: "",
  media: "audio" as const,
  localStream: null,
  remoteStream: null,
  muted: false,
  cameraOn: false,
  startedAt: null,
};
