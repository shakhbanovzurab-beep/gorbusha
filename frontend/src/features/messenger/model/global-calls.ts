import { refreshDomains } from "@/lib/resource-domains";

import { currentAccount } from "../api/messaging-api";
import { joinSocket, type SocketSeat } from "./account-socket";
import { callNetworkBack } from "./call";
import { handleCallFrame } from "./call-frames";
import { unlockRinging } from "./call-ring";
import { type CallFrame, flushCallFrames, setCallSender } from "./call-transport";
import { Deliveries } from "./deliveries";
import { answerServiceWorker } from "./push-calls";

const COUNTED = new Set(["message", "message.deleted", "read", "conversation.changed"]);
const COUNT_AFTER_MS = 1_500;
const RETRY_ACCOUNT_MS = 10_000;

const newSeqOf = (frame: Record<string, unknown>, ownAccount: string): number => {
  const row = frame.message as { seq?: number; sender?: { account_id?: string } } | undefined;
  return row?.sender?.account_id === ownAccount ? Number.NaN : Number(row?.seq);
};

/** Место звонков и квитанций у сокета аккаунта: оно занято на каждой странице кабинета. */
function sit(accountId: string): () => void {
  let seat: SocketSeat | null = null;
  let counting: number | null = null;
  let connected = false;
  const deliveries = new Deliveries((frame) => seat?.send(frame) ?? false);
  // Счётчики навигации перечитываются по событию, а не раз в несколько секунд.
  const recount = () => {
    counting ??= window.setTimeout(() => {
      counting = null;
      refreshDomains(["messages"]);
    }, COUNT_AFTER_MS);
  };
  const ready = () => {
    flushCallFrames();
    callNetworkBack();
    void deliveries.catchUp().catch(() => undefined);
  };
  const listener = {
    frame: (frame: Record<string, unknown>) => {
      const type = String(frame.type);
      if (type.startsWith("call.")) handleCallFrame(frame as CallFrame, accountId);
      if (type === "message") deliveries.arrived(String(frame.conversation_id ?? ""), newSeqOf(frame, accountId));
      if (COUNTED.has(type)) recount();
    },
    status: (open: boolean) => {
      connected = open;
    },
    // Сокет может быть уже открыт: место в этот миг ещё не занято, поэтому — следующим шагом.
    ready: () => queueMicrotask(ready),
  };
  seat = joinSocket(accountId, listener);
  setCallSender((frame) => seat?.send(frame) ?? false);
  const stopAnswering = answerServiceWorker(() => connected);
  return () => {
    deliveries.stop();
    if (counting !== null) window.clearTimeout(counting);
    setCallSender(null);
    stopAnswering();
    seat?.leave();
  };
}

/** Keeps call signalling alive on every cabinet page; returns the cleanup. */
export function connectGlobalCalls(): () => void {
  let alive = true;
  let leave: (() => void) | null = null;
  let retry: number | null = null;
  const unlock = () => unlockRinging();
  window.addEventListener("pointerdown", unlock, { once: true, passive: true });
  window.addEventListener("keydown", unlock, { once: true });
  window.addEventListener("online", callNetworkBack);

  const join = async () => {
    try {
      const account = await currentAccount();
      if (alive) leave = sit(account.account_id);
    } catch {
      // Кабинет открылся без сети: звонки подключатся, когда она появится.
      if (alive) retry = window.setTimeout(() => void join(), RETRY_ACCOUNT_MS);
    }
  };
  void join();

  return () => {
    alive = false;
    if (retry !== null) window.clearTimeout(retry);
    window.removeEventListener("pointerdown", unlock);
    window.removeEventListener("keydown", unlock);
    window.removeEventListener("online", callNetworkBack);
    leave?.();
  };
}
