import { toast } from "sonner";

import { callRuntime, useCallStore } from "./call";
import { sendCallFrame } from "./call-transport";

let ownAccount: string | null = null;

/** Remember which account this page is, so its own relayed signals are ignored. */
export function setCallAccount(accountId: string | null): void {
  ownAccount = accountId;
}

/** Apply a signalling frame from the conversation socket; own echoes are ignored. */
export function handleCallFrame(frame: Record<string, unknown>, accountId: string | null, peerName?: string): void {
  if (accountId !== null) ownAccount = accountId;
  if (frame.from === ownAccount) return;
  const state = useCallStore.getState();
  const type = String(frame.type);
  const callId = String(frame.call_id ?? "");
  if (callId === "") return;

  if (type === "call.invite") {
    if (state.status !== "idle") {
      sendCallFrame({ type: "call.decline", conversation_id: frame.conversation_id, call_id: callId });
      return;
    }
    callRuntime.incoming(String(frame.sdp ?? ""));
    useCallStore.setState({
      status: "incoming",
      callId,
      conversationId: String(frame.conversation_id ?? ""),
      peerName: peerName ?? "Собеседник",
      media: frame.media === "video" ? "video" : "audio",
      localStream: null,
      remoteStream: null,
      muted: false,
      cameraOn: false,
      startedAt: null,
    });
    return;
  }

  if (state.callId !== callId) return;

  if (type === "call.answer") {
    void callRuntime.answer(String(frame.sdp ?? ""));
    return;
  }

  if (type === "call.ice" && typeof frame.candidate === "object" && frame.candidate !== null) {
    callRuntime.candidate(frame.candidate as RTCIceCandidateInit);
    return;
  }

  if (type === "call.decline") {
    toast.info("Звонок отклонён");
    callRuntime.finish(false);
    return;
  }

  if (type === "call.end") {
    toast.info(frame.outcome === "missed" ? "Пропущенный звонок" : "Звонок завершён");
    callRuntime.finish(false);
  }
}
