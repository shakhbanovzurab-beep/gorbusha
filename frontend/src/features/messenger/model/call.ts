import { toast } from "sonner";

import { deviceErrorText, openDevices, stopStream } from "./call-devices";
import { guardCall } from "./call-guards";
import { CallSession, type SessionEnd } from "./call-session";
import { type CallMedia, IDLE, useCallStore } from "./call-state";
import { type CallFrame, dropCallFrames, hasCallTransport, sendCallFrame } from "./call-transport";
import { iceServers } from "./ice-servers";
import { stopPlayback } from "./playback";

// Столько же звонит вызов на сервере; входящему — запас на дорогу его последнего кадра.
const RING_MS = 60_000;
const RING_GRACE_MS = 5_000;
const ENDED: Record<SessionEnd, string> = {
  lost: "Связь прервалась",
  tampered: "Звонок прерван: соединение не прошло проверку шифрования",
  failed: "Не удалось соединиться",
};

let session: CallSession | null = null;
let invite: CallFrame | null = null;
// Адреса звонящего, пришедшие, пока вызов ещё звонит: соединения для них пока нет.
let early: CallFrame[] = [];
let ringTimer: number | null = null;
let releaseGuards: (() => void) | null = null;
// Повтор приглашения после переподключения не должен звонить второй раз о законченном звонке.
const finished = new Set<string>();

const read = useCallStore.getState;
const isCurrent = (callId: string) => read().callId === callId;

function ringFor(milliseconds: number, unanswered: () => void): void {
  if (ringTimer !== null) window.clearTimeout(ringTimer);
  ringTimer = window.setTimeout(unanswered, milliseconds);
}

function stopRing(): void {
  if (ringTimer !== null) window.clearTimeout(ringTimer);
  ringTimer = null;
}

/** Закрыть звонок здесь; `closing` — чем сказать об этом другой стороне. */
export function finishCall(closing: "call.end" | "call.decline" | null = null): void {
  const { callId, conversationId, media, localStream } = read();
  if (callId === null || conversationId === null) return;
  finished.add(callId);
  if (closing) sendCallFrame({ type: closing, call_id: callId, conversation_id: conversationId, media });
  stopRing();
  session?.close();
  session = null;
  invite = null;
  early = [];
  releaseGuards?.();
  releaseGuards = null;
  stopStream(localStream);
  dropCallFrames(callId);
  useCallStore.setState(IDLE);
}

function open(callId: string, conversationId: string, caller: boolean): CallSession {
  stopPlayback();
  releaseGuards ??= guardCall(() => finishCall("call.end"));
  session = new CallSession({ callId, conversationId }, caller, (reason) => {
    if (!isCurrent(callId)) return;
    toast.error(ENDED[reason]);
    finishCall("call.end");
  });
  return session;
}

/** Микрофон открылся; звонок могли закончить, пока человек отвечал на вопрос браузера. */
function show(callId: string, stream: MediaStream): boolean {
  if (!isCurrent(callId)) {
    stopStream(stream);
    return false;
  }
  useCallStore.setState({ localStream: stream, cameraOn: stream.getVideoTracks().length > 0 });
  return true;
}

export async function startCall(chat: { id: string; name: string }, media: CallMedia): Promise<void> {
  if (read().status !== "idle") return;
  if (!hasCallTransport()) {
    toast.error("Нет соединения с сервером", { description: "Попробуйте ещё раз через несколько секунд" });
    return;
  }
  const callId = crypto.randomUUID();
  useCallStore.setState({
    ...IDLE,
    status: "outgoing",
    callId,
    conversationId: chat.id,
    peerName: chat.name,
    media,
    peerCameraOn: media === "video",
  });
  void iceServers();
  try {
    const stream = await openDevices(media);
    if (!show(callId, stream)) return;
    ringFor(RING_MS, () => {
      toast.info("Нет ответа");
      finishCall("call.end");
    });
    await open(callId, chat.id, true).invite(stream, media);
  } catch (error) {
    if (!isCurrent(callId)) return;
    toast.error("Звонок не начался", { description: deviceErrorText(error) });
    finishCall("call.end");
  }
}

/** Показать входящий вызов; повтор известного и вызов во время другого разговора его не прерывают. */
export function ring(frame: CallFrame, conversationId: string, peerName: string): void {
  if (finished.has(frame.call_id) || isCurrent(frame.call_id)) return;
  const now = read();
  // Позвонили друг другу одновременно: сервер выбрал вызов собеседника, и оба уже хотят говорить.
  const crossed = now.status === "outgoing" && now.conversationId === conversationId;
  if (now.status !== "idle" && !crossed) {
    toast.info(`${peerName} звонит вам`, { description: "Вы уже разговариваете. Вызов останется в переписке" });
    return;
  }
  if (crossed) finishCall();
  invite = frame;
  const media: CallMedia = frame.media === "video" ? "video" : "audio";
  useCallStore.setState({
    ...IDLE,
    status: "incoming",
    callId: frame.call_id,
    conversationId,
    peerName,
    media,
    peerCameraOn: media === "video",
  });
  ringFor(RING_MS + RING_GRACE_MS, () => finishCall());
  void iceServers();
  if (crossed) void acceptCall();
}

export async function acceptCall(): Promise<void> {
  const { status, callId, conversationId, media } = read();
  if (status !== "incoming" || callId === null || conversationId === null || invite === null) return;
  const accepted = invite;
  stopRing();
  useCallStore.setState({ status: "connecting" });
  const devices = openDevices(media).then((stream) => {
    if (!show(callId, stream)) throw new Error("звонок уже окончен");
    return stream;
  });
  const mine = open(callId, conversationId, false);
  for (const frame of early.splice(0)) if (frame.call_id === callId) mine.receive(frame);
  try {
    await mine.accept(accepted, devices);
  } catch (error) {
    if (!isCurrent(callId)) return;
    toast.error("Не удалось принять звонок", { description: deviceErrorText(error) });
    finishCall("call.decline");
  }
}

export const declineCall = () => finishCall("call.decline");
export const hangUp = () => finishCall("call.end");

/** Кадр переговоров текущего звонка. */
export function passToCall(frame: CallFrame): void {
  if (!isCurrent(frame.call_id)) return;
  if (session) {
    if (frame.type === "call.answer") stopRing();
    session.receive(frame);
  } else if (frame.type === "call.ice") early.push(frame);
}

export const callNetworkBack = () => session?.networkBack();

/** Подменить картинку собеседнику без новых переговоров; null — камера выключена. */
export const sendCamera = (track: MediaStreamTrack | null) => session?.setCamera(track) ?? Promise.resolve();
export const tellCallState = () => session?.tellState();

export function toggleMute(): void {
  const muted = !read().muted;
  for (const track of read().localStream?.getAudioTracks() ?? []) track.enabled = !muted;
  useCallStore.setState({ muted });
  session?.tellState();
}
