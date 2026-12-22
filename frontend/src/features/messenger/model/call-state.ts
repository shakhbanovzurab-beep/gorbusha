import { create } from "zustand";

export type CallMedia = "audio" | "video";
export type CallStatus = "idle" | "outgoing" | "incoming" | "connecting" | "active";

/** `checking` — ключ ещё не сверен, `ready` — эмодзи можно сравнить, `unknown` — у собеседника старая версия. */
export type CallKey = { state: "checking" | "unknown" } | { state: "ready"; emoji: string[] };

/** Что показывает поверхность звонка. Менять состояние может только модель звонка. */
export interface CallState {
  status: CallStatus;
  callId: string | null;
  conversationId: string | null;
  peerName: string;
  media: CallMedia;
  localStream: MediaStream | null;
  remoteStream: MediaStream | null;
  muted: boolean;
  cameraOn: boolean;
  /** Фронтальная камера показывается себе зеркально, задняя — как есть. */
  frontCamera: boolean;
  peerMuted: boolean;
  peerCameraOn: boolean;
  /** Связь пропала и восстанавливается; звонок ещё не окончен. */
  reconnecting: boolean;
  weak: boolean;
  /** Браузер не дал включить звук без нажатия. */
  soundBlocked: boolean;
  minimized: boolean;
  startedAt: number | null;
  key: CallKey;
}

export const IDLE: CallState = {
  status: "idle",
  callId: null,
  conversationId: null,
  peerName: "",
  media: "audio",
  localStream: null,
  remoteStream: null,
  muted: false,
  cameraOn: false,
  frontCamera: true,
  peerMuted: false,
  peerCameraOn: false,
  reconnecting: false,
  weak: false,
  soundBlocked: false,
  minimized: false,
  startedAt: null,
  key: { state: "checking" },
};

export const useCallStore = create<CallState>(() => IDLE);
