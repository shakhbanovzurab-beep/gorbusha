import { SendHorizontal } from "lucide-react";

import { VideoRecordIcon, VoiceRecordIcon } from "./record-icons";
import type { RecordingMode } from "./use-recorder";

const BUTTON =
  "flex size-10 shrink-0 items-center justify-center rounded-full text-foreground transition-opacity hover:opacity-60 focus-visible:ring-3 focus-visible:ring-ring/30 focus-visible:outline-none";

/** The send button, or the record button whose double click switches voice and video notes. */
export function ComposerActions({
  hasText,
  mode,
  onSend,
  onRecordClick,
  onRecordDoubleClick,
}: {
  hasText: boolean;
  mode: RecordingMode;
  onSend: () => void;
  onRecordClick: () => void;
  onRecordDoubleClick: () => void;
}) {
  if (hasText) {
    return (
      <button type="button" onClick={onSend} aria-label="Отправить" className={BUTTON}>
        <SendHorizontal className="size-6" />
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={onRecordClick}
      onDoubleClick={onRecordDoubleClick}
      aria-label={mode === "voice" ? "Записать голосовое" : "Записать видеокружок"}
      aria-pressed={mode === "video"}
      title={mode === "voice" ? "Голосовое · двойной клик — видеокружок" : "Видеокружок · двойной клик — голосовое"}
      className={BUTTON}
    >
      <span key={mode} className="flex animate-in duration-200 zoom-in-75">
        {mode === "voice" ? <VoiceRecordIcon className="size-6" /> : <VideoRecordIcon className="size-6" />}
      </span>
    </button>
  );
}
