import { toast } from "sonner";

import { finishCall, passToCall, ring } from "./call";
import { useCallStore } from "./call-state";
import { type CallFrame, DEVICE } from "./call-transport";

const REFUSED: Readonly<Record<string, string>> = {
  call_busy: "Собеседник уже разговаривает",
  call_taken: "Звонок принят на другом устройстве",
  call_over: "Звонок уже завершён",
  conversation_blocked: "Чат заблокирован",
};

/** Чем кончился звонок, со стороны этого человека; null — говорить нечего. */
export function endingText(outcome: unknown, caller: boolean, connected: boolean): string | null {
  if (connected) return "Звонок завершён";
  if (outcome === "declined") return caller ? "Звонок отклонён" : null;
  if (outcome === "missed") return caller ? "Нет ответа" : "Пропущенный звонок";
  return "Звонок завершён";
}

function onEnd(frame: CallFrame): void {
  const { status } = useCallStore.getState();
  const text = endingText(
    frame.type === "call.decline" ? "declined" : frame.outcome,
    status === "outgoing",
    status === "active" || status === "connecting",
  );
  finishCall();
  if (text) toast.info(text);
}

/** Своё же устройство: сервер рассылает кадры звонка обеим сторонам целиком. */
function onOwnFrame(frame: CallFrame): void {
  if (frame.device === DEVICE || useCallStore.getState().status !== "incoming") return;
  if (frame.type === "call.answer") {
    finishCall();
    toast.info(REFUSED.call_taken);
  } else if (frame.type === "call.decline" || frame.type === "call.end") finishCall();
}

/** Apply a signalling frame of the account's socket. */
export function handleCallFrame(frame: CallFrame, ownAccount: string | null): void {
  const own = ownAccount !== null && frame.from === ownAccount;
  if (frame.type === "call.invite") {
    if (!own) ring(frame, String(frame.conversation_id ?? ""), String(frame.from_name || "Собеседник"));
    return;
  }
  if (useCallStore.getState().callId !== frame.call_id) return;
  if (own) onOwnFrame(frame);
  else if (frame.type === "call.end" || frame.type === "call.decline") onEnd(frame);
  else if (frame.type === "call.refused") {
    finishCall();
    // Встречный вызов не отказ: его приглашение уже пришло или придёт следом и зазвонит само.
    if (frame.code !== "call_crossed") toast.info(REFUSED[String(frame.code)] ?? "Звонок не состоялся");
  } else passToCall(frame);
}
