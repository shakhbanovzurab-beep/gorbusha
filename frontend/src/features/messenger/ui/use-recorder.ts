import { useEffect, useEffectEvent, useRef, useState } from "react";

import { toast } from "sonner";

import { useCallStore } from "../model/call-state";
import { stopPlayback } from "../model/playback";
import { MAX_RECORDING_SECONDS, Recording, type RecordingMode, recordingErrorText, type Take } from "../model/recorder";

/** Запись на экране: идёт (палец держат или она закреплена), на паузе или готова и ждёт решения. */
export type RecorderState =
  | { phase: "idle" | "opening" }
  | { phase: "live"; recording: Recording; locked: boolean; paused: boolean }
  | { phase: "review"; take: Take; url: string };

const TICK_MS = 250;
const SHORTEST_SECONDS = 0.5;

const inCall = () => {
  const { status } = useCallStore.getState();
  return status === "active" || status === "connecting";
};

/**
 * Запись голосового и видеосообщения. Лимит, звонок и отобранный микрофон не отправляют и не теряют её: запись
 * останавливается и ждёт человека.
 */
export function useRecorder(onSend: (take: Take) => void) {
  const [state, setState] = useState<RecorderState>({ phase: "idle" });
  const current = useRef<Recording | null>(null);
  // Человек отпустил палец или ушёл раньше, чем браузер открыл микрофон.
  const wanted = useRef<{ locked: boolean } | null>(null);
  // Адрес готовой записи для прослушивания; отзывается, когда она отправлена или выброшена.
  const reviewed = useRef<string | null>(null);

  const finish = async (send: boolean) => {
    const recording = current.current;
    if (!recording) return;
    current.current = null;
    const take = await recording.finish();
    if (take === null) {
      toast.error("Запись не получилась", { description: "Микрофон не передал звук. Проверьте его и запишите заново" });
      setState({ phase: "idle" });
    } else if (send) {
      onSend(take);
      setState({ phase: "idle" });
    } else {
      // Ссылку отзывает drop: при отправке, удалении записи и уходе с экрана.
      // react-doctor-disable-next-line react-doctor/no-create-object-url-without-revoke
      const url = URL.createObjectURL(take.blob);
      reviewed.current = url;
      setState({ phase: "review", take, url });
    }
  };

  const start = async (mode: RecordingMode, locked: boolean) => {
    if (current.current || wanted.current) return;
    if (useCallStore.getState().status !== "idle") {
      toast.info("Во время звонка записать сообщение нельзя");
      return;
    }
    const wish = { locked };
    wanted.current = wish;
    stopPlayback();
    setState({ phase: "opening" });
    try {
      const recording = await Recording.open(mode, () => void finish(false));
      if (wanted.current !== wish) {
        recording.cancel();
        return;
      }
      current.current = recording;
      setState({ phase: "live", recording, locked: wish.locked, paused: false });
      wanted.current = null;
    } catch (error) {
      if (wanted.current !== wish) return;
      wanted.current = null;
      setState({ phase: "idle" });
      toast.error("Запись не началась", { description: recordingErrorText(error) });
    }
  };

  const drop = () => {
    wanted.current = null;
    current.current?.cancel();
    current.current = null;
    if (reviewed.current !== null) URL.revokeObjectURL(reviewed.current);
    reviewed.current = null;
  };
  const cancel = () => {
    drop();
    setState({ phase: "idle" });
  };

  const change = (next: { locked?: true; paused?: boolean }) =>
    setState((now) => (now.phase === "live" ? { ...now, ...next } : now));

  // Лимит и начавшийся звонок останавливают запись, но не отправляют её.
  const live = state.phase === "live";
  const hold = useEffectEvent(() => void finish(false));
  useEffect(() => {
    if (!live) return;
    const look = () => {
      if (inCall() || (current.current?.seconds ?? 0) >= MAX_RECORDING_SECONDS) hold();
    };
    const stop = useCallStore.subscribe(look);
    const timer = window.setInterval(look, TICK_MS);
    return () => {
      stop();
      window.clearInterval(timer);
    };
  }, [live]);

  const leave = useEffectEvent(drop);
  useEffect(() => () => leave(), []);

  return {
    state,
    start,
    cancel,
    lock: () => {
      if (wanted.current) wanted.current.locked = true;
      change({ locked: true });
    },
    pause: () => {
      current.current?.pause();
      change({ paused: true });
    },
    resume: () => {
      current.current?.resume();
      change({ paused: false });
    },
    finish: () => void finish(true),
    /** Палец отпустили: запись уходит, а случайное касание короче полусекунды — нет. */
    release: () => {
      if ((current.current?.seconds ?? 0) >= SHORTEST_SECONDS) void finish(true);
      else {
        cancel();
        toast.info("Удерживайте кнопку, чтобы записать сообщение");
      }
    },
    review: () => void finish(false),
  };
}

export type Recorder = ReturnType<typeof useRecorder>;
