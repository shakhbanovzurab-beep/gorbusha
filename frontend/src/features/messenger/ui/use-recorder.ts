import { useEffect, useRef, useState } from "react";

export type RecordingMode = "voice" | "video";

/** The longest voice message or video note the composer records. */
export const MAX_RECORDING_SECONDS = 120;

export interface RecordingResult {
  blob: Blob;
  seconds: number;
}

// Сначала MP4 с AAC/H.264 — его играют и Chrome, и Safari, и iPhone; где браузер так не пишет,
// Chrome и Firefox пишут WebM, а Safari — свой MP4.
const MIME_TYPES: Record<RecordingMode, string[]> = {
  voice: ["audio/mp4;codecs=mp4a.40.2", "audio/webm;codecs=opus", "audio/webm", "audio/mp4"],
  video: [
    "video/mp4;codecs=avc1.42E01E,mp4a.40.2",
    "video/webm;codecs=vp9,opus",
    "video/webm;codecs=vp8,opus",
    "video/webm",
    "video/mp4",
  ],
};

const pickMime = (mode: RecordingMode) => {
  if (typeof MediaRecorder === "undefined") return "";
  return MIME_TYPES[mode].find((type) => MediaRecorder.isTypeSupported(type)) ?? "";
};

/** Records a voice message or a video note through the browser's MediaRecorder. */
export function useRecorder() {
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [levels, setLevels] = useState<number[]>([]);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const levelsRef = useRef<number[]>([]);
  const stoppingRef = useRef(false);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const startedAtRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const release = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (audioContextRef.current) {
      void audioContextRef.current.close();
      audioContextRef.current = null;
    }
    levelsRef.current = [];
    setLevels([]);
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    recorderRef.current = null;
    stoppingRef.current = false;
    setStream(null);
    setRecording(false);
  };

  /** Live microphone amplitude for the waveform, the way Telegram animates a voice recording. */
  const startLevels = (media: MediaStream) => {
    try {
      const context = new AudioContext();
      const source = context.createMediaStreamSource(media);
      const analyser = context.createAnalyser();
      analyser.fftSize = 256;
      source.connect(analyser);
      audioContextRef.current = context;
      levelsRef.current = Array.from({ length: 64 }, () => 0.08);
      setLevels([...levelsRef.current]);
      const buffer = new Uint8Array(analyser.fftSize);
      let last = 0;
      const tick = (time: number) => {
        if (time - last >= 70) {
          last = time;
          analyser.getByteTimeDomainData(buffer);
          let sum = 0;
          for (const value of buffer) {
            const wave = (value - 128) / 128;
            sum += wave * wave;
          }
          const level = Math.min(1, Math.max(0.06, Math.sqrt(sum / buffer.length) * 4.5));
          levelsRef.current = [...levelsRef.current.slice(1), level];
          setLevels([...levelsRef.current]);
        }
        rafRef.current = requestAnimationFrame(tick);
      };
      rafRef.current = requestAnimationFrame(tick);
    } catch {
      // A blocked audio context only loses the waveform; the voice message still records.
    }
  };

  const start = async (mode: RecordingMode) => {
    if (recorderRef.current) return { ok: true as const };
    try {
      const media = await navigator.mediaDevices.getUserMedia(
        mode === "voice"
          ? { audio: true }
          : {
              audio: true,
              video: { facingMode: "user", width: { ideal: 480 }, height: { ideal: 480 } },
            },
      );
      const mimeType = pickMime(mode);
      // Речь и кружок пишутся с умеренным битрейтом: двухминутный кружок остаётся десятками
      // мегабайт, а не сотнями.
      const bitrate =
        mode === "voice"
          ? { audioBitsPerSecond: 48_000 }
          : { audioBitsPerSecond: 64_000, videoBitsPerSecond: 1_500_000 };
      const recorder = new MediaRecorder(media, mimeType ? { mimeType, ...bitrate } : bitrate);
      chunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.start(200);
      recorderRef.current = recorder;
      streamRef.current = media;
      setStream(media);
      startedAtRef.current = Date.now();
      setSeconds(0);
      setRecording(true);
      timerRef.current = setInterval(() => setSeconds(Math.floor((Date.now() - startedAtRef.current) / 1000)), 250);
      if (mode === "voice") startLevels(media);
      return { ok: true as const };
    } catch (error) {
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      const denied = error instanceof DOMException && error.name === "NotAllowedError";
      return {
        ok: false as const,
        message: denied
          ? "Разрешите доступ к микрофону и камере в настройках браузера."
          : "Не удалось начать запись: проверьте камеру и микрофон.",
      };
    }
  };

  const stop = () =>
    new Promise<RecordingResult | null>((resolve) => {
      const recorder = recorderRef.current;
      if (!recorder || recorder.state === "inactive" || stoppingRef.current) {
        resolve(null);
        return;
      }
      stoppingRef.current = true;
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        const measured = Math.max(1, Math.round((Date.now() - startedAtRef.current) / 1000));
        release();
        setSeconds(0);
        resolve({ blob, seconds: measured });
      };
      recorder.stop();
    });

  const cancel = () => {
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      recorder.onstop = null;
      recorder.stop();
    }
    release();
    setSeconds(0);
  };

  useEffect(
    () => () => {
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== "inactive") {
        recorder.onstop = null;
        recorder.stop();
      }
      if (timerRef.current) clearInterval(timerRef.current);
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      if (audioContextRef.current) void audioContextRef.current.close();
      streamRef.current?.getTracks().forEach((track) => track.stop());
    },
    [],
  );

  return { recording, seconds, stream, levels, start, stop, cancel };
}
