import { toast } from "sonner";
import { create } from "zustand";

import { cameraEnabled, iceServers, requestMicrophone, stopStream } from "./call-peer";
import { type CallStore, IDLE } from "./call-state";
import { sendCallFrame } from "./call-transport";
import { forgetCallKey, verifyCall } from "./call-verification";

let peer: RTCPeerConnection | null = null;
let pendingOffer: RTCSessionDescriptionInit | null = null;
let pendingCandidates: RTCIceCandidateInit[] = [];
let remoteReady = false;
let ringTimer: number | null = null;

async function flushCandidates(): Promise<void> {
  const connection = peer;
  if (connection === null || !remoteReady) return;
  const queued = pendingCandidates;
  pendingCandidates = [];
  await Promise.all(queued.map((candidate) => connection.addIceCandidate(candidate).catch(() => undefined)));
}

function buildPeer(): RTCPeerConnection {
  const connection = new RTCPeerConnection({ iceServers: iceServers() });
  connection.onicecandidate = (event) => {
    if (event.candidate) {
      sendCallFrame({
        type: "call.ice",
        conversation_id: useCallStore.getState().conversationId,
        call_id: useCallStore.getState().callId,
        candidate: event.candidate.toJSON(),
      });
    }
  };
  connection.ontrack = (event) => {
    const stream = useCallStore.getState().remoteStream ?? new MediaStream();
    stream.addTrack(event.track);
    useCallStore.setState({ remoteStream: stream });
  };
  connection.onconnectionstatechange = () => {
    if (connection.connectionState === "connected") {
      useCallStore.setState({ status: "active", startedAt: Date.now() });
      void verifyCall(connection, useCallStore.getState().callId);
    } else if (connection.connectionState === "failed") {
      toast.error("Связь прервалась");
      finish(false);
    }
  };
  return connection;
}

function addLocalTracks(connection: RTCPeerConnection, stream: MediaStream): void {
  for (const track of stream.getTracks()) connection.addTrack(track, stream);
}

function finish(notify: boolean): void {
  const { callId, conversationId, media, status, startedAt } = useCallStore.getState();
  if (notify && callId && conversationId) {
    const outcome = status === "active" ? "ended" : "missed";
    const duration = status === "active" && startedAt ? Math.floor((Date.now() - startedAt) / 1000) : 0;
    sendCallFrame({
      type: "call.end",
      conversation_id: conversationId,
      call_id: callId,
      media,
      outcome,
      duration,
    });
  }
  if (ringTimer !== null) {
    window.clearTimeout(ringTimer);
    ringTimer = null;
  }
  stopStream(useCallStore.getState().localStream);
  peer?.close();
  peer = null;
  pendingOffer = null;
  pendingCandidates = [];
  remoteReady = false;
  forgetCallKey();
  useCallStore.setState(IDLE);
}

export const useCallStore = create<CallStore>((set, get) => ({
  ...IDLE,

  start: async (chat, media) => {
    if (get().status !== "idle") return;
    try {
      const stream = await requestMicrophone(media);
      const callId = crypto.randomUUID();
      set({
        status: "outgoing",
        callId,
        conversationId: chat.id,
        peerName: chat.name,
        media,
        localStream: stream,
        cameraOn: media === "video",
      });
      peer = buildPeer();
      addLocalTracks(peer, stream);
      const offer = await peer.createOffer();
      // The invite goes before gathering starts, so no ICE can arrive ahead of its call id.
      sendCallFrame({
        type: "call.invite",
        conversation_id: chat.id,
        call_id: callId,
        media,
        sdp: offer.sdp,
      });
      await peer.setLocalDescription(offer);
      ringTimer = window.setTimeout(() => {
        const state = useCallStore.getState();
        if (state.status === "outgoing" || state.status === "connecting") {
          toast.info("Нет ответа");
          state.hangup();
        }
      }, 30_000);
    } catch {
      toast.error("Не удалось получить доступ к микрофону или камере");
      finish(false);
    }
  },

  accept: async () => {
    const { callId, conversationId, media, peerName } = get();
    if (callId === null || conversationId === null || pendingOffer === null) return;
    try {
      const stream = await requestMicrophone(media);
      set({ localStream: stream, cameraOn: media === "video", status: "connecting", peerName });
      peer = buildPeer();
      addLocalTracks(peer, stream);
      await peer.setRemoteDescription(pendingOffer);
      remoteReady = true;
      await flushCandidates();
      const answer = await peer.createAnswer();
      await peer.setLocalDescription(answer);
      sendCallFrame({
        type: "call.answer",
        conversation_id: conversationId,
        call_id: callId,
        sdp: answer.sdp,
      });
    } catch {
      toast.error("Не удалось принять звонок");
      get().decline();
    }
  },

  decline: () => {
    const { callId, conversationId, media } = get();
    if (callId && conversationId) {
      sendCallFrame({ type: "call.decline", conversation_id: conversationId, call_id: callId, media });
    }
    finish(false);
  },

  hangup: () => finish(true),

  toggleMute: () => {
    const stream = get().localStream;
    const next = !get().muted;
    for (const track of stream?.getAudioTracks() ?? []) track.enabled = !next;
    set({ muted: next });
  },

  toggleCamera: () => {
    const stream = get().localStream;
    const next = !get().cameraOn;
    for (const track of stream?.getVideoTracks() ?? []) track.enabled = next;
    set({ cameraOn: next && cameraEnabled(stream) });
  },
}));

/** The signalling side's access to the call's private WebRTC state. */
export const callRuntime = {
  incoming: (sdp: string) => {
    pendingOffer = { type: "offer", sdp };
    pendingCandidates = [];
    remoteReady = false;
  },
  answer: async (sdp: string) => {
    if (ringTimer !== null) {
      window.clearTimeout(ringTimer);
      ringTimer = null;
    }
    if (peer === null) return;
    await peer.setRemoteDescription({ type: "answer", sdp });
    remoteReady = true;
    await flushCandidates();
    useCallStore.setState({ status: "connecting" });
  },
  candidate: (candidate: RTCIceCandidateInit) => {
    if (peer !== null && remoteReady) void peer.addIceCandidate(candidate).catch(() => undefined);
    else pendingCandidates.push(candidate);
  },
  finish: (notify: boolean) => finish(notify),
};
