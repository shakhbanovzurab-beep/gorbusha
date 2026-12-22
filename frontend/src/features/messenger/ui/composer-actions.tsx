import { Check, SendHorizontal } from "lucide-react";

import type { RecordingMode } from "../model/recorder";
import { VideoRecordIcon, VoiceRecordIcon } from "./record-icons";
import type { useHoldToRecord } from "./use-hold-to-record";

const BUTTON =
  "flex size-11 shrink-0 touch-none select-none items-center justify-center rounded-full transition-opacity hover:opacity-70 focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/40";

/** Отправить сообщение или сохранить изменённое. Фокус остаётся в поле: клавиатура телефона не прячется. */
export function SendButton({ editing, onSend }: { editing: boolean; onSend: () => void }) {
  return (
    <button
      type="button"
      onPointerDown={(event) => event.preventDefault()}
      onClick={onSend}
      aria-label={editing ? "Сохранить изменения" : "Отправить"}
      className={`${BUTTON} text-primary`}
    >
      {editing ? (
        <Check className="size-6" aria-hidden="true" />
      ) : (
        <SendHorizontal className="size-6" aria-hidden="true" />
      )}
    </button>
  );
}

/** Запись: нажатием мыши или удержанием пальца; двойное нажатие меняет голос на видео и обратно. */
export function RecordButton({
  mode,
  handlers,
}: {
  mode: RecordingMode;
  handlers: ReturnType<typeof useHoldToRecord>["handlers"];
}) {
  const voice = mode === "voice";
  return (
    <button
      type="button"
      {...handlers}
      aria-label={voice ? "Записать голосовое сообщение" : "Записать видеосообщение"}
      title={voice ? "Голосовое сообщение. Двойное нажатие — видео" : "Видеосообщение. Двойное нажатие — голос"}
      className={BUTTON}
    >
      {voice ? <VoiceRecordIcon className="size-6" /> : <VideoRecordIcon className="size-6" />}
    </button>
  );
}
