import type { CallMedia } from "./call-state";

const VOICE: MediaTrackConstraints = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };

const pictureOf = (front: boolean): MediaTrackConstraints => ({
  width: { ideal: 1280 },
  height: { ideal: 720 },
  frameRate: { ideal: 30, max: 30 },
  facingMode: front ? "user" : "environment",
});

/** Только доступ решает человек; остальное — занятая или отсутствующая камера, без неё можно говорить голосом. */
const isRefusal = (error: unknown) => error instanceof DOMException && error.name === "NotAllowedError";

/** Микрофон, а для видеозвонка и камера. Камеры нет — звонок идёт голосом. */
export async function openDevices(media: CallMedia): Promise<MediaStream> {
  if (media === "audio") return navigator.mediaDevices.getUserMedia({ audio: VOICE });
  try {
    return await navigator.mediaDevices.getUserMedia({ audio: VOICE, video: pictureOf(true) });
  } catch (error) {
    if (isRefusal(error)) throw error;
    return navigator.mediaDevices.getUserMedia({ audio: VOICE });
  }
}

export async function openCamera(front: boolean): Promise<MediaStreamTrack> {
  const stream = await navigator.mediaDevices.getUserMedia({ video: pictureOf(front) });
  return stream.getVideoTracks()[0];
}

export function stopStream(stream: MediaStream | null): void {
  for (const track of stream?.getTracks() ?? []) track.stop();
}

/** Почему микрофон или камера не открылись, словами человека. */
export function deviceErrorText(error: unknown): string {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError") return "Разрешите доступ к микрофону и камере в настройках браузера";
  if (name === "NotFoundError") return "Микрофон или камера не найдены";
  if (name === "NotReadableError") return "Микрофон или камера заняты другой программой";
  return "Не удалось включить микрофон или камеру";
}
