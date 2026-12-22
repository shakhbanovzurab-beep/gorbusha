import { useEffect, useState } from "react";

import { SendHorizontal, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";

import { MAX_RECORDING_SECONDS, type Take } from "../model/recorder";
import { recordingWaveform } from "../model/waveform";
import { AudioPlayer } from "./audio-player";
import { VideoNote } from "./video-note";

/** Готовая запись до отправки: прослушать, выбросить или отправить. */
export function RecordingReview({
  take,
  url,
  onDiscard,
  onSend,
}: {
  take: Take;
  /** Адрес записи для прослушивания. */
  url: string;
  onDiscard: () => void;
  onSend: (waveform: number[] | null) => void;
}) {
  const [waveform, setWaveform] = useState<number[] | null>(null);
  useEffect(() => {
    if (take.mode === "voice") void recordingWaveform(take.blob).then(setWaveform);
  }, [take]);

  return (
    <div className="min-w-0 flex-1">
      {take.mode === "video" ? (
        <div className="mb-3 flex justify-center">
          <VideoNote url={url} seconds={take.seconds} />
        </div>
      ) : null}
      {take.seconds >= MAX_RECORDING_SECONDS ? (
        <p role="status" className="mb-2 text-center text-muted-foreground text-xs">
          Запись остановлена: длиннее 2 минут нельзя
        </p>
      ) : null}
      <div className="flex min-h-11 items-center gap-2 rounded-2xl border bg-background px-1.5 py-1">
        <Button type="button" variant="ghost" size="icon" onClick={onDiscard} aria-label="Удалить запись">
          <Trash2 aria-hidden="true" />
        </Button>
        <div className="min-w-0 flex-1">
          {take.mode === "voice" ? (
            <AudioPlayer url={url} seconds={take.seconds} waveform={waveform ?? undefined} onDark={false} />
          ) : null}
        </div>
        <Button type="button" size="icon" onClick={() => onSend(waveform)} aria-label="Отправить запись">
          <SendHorizontal aria-hidden="true" />
        </Button>
      </div>
    </div>
  );
}
