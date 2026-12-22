import { useRef } from "react";

import { cn } from "cn";
import { Pause, Play } from "lucide-react";

import { nextRate, usePlaybackRate } from "../model/playback";
import { duration } from "./format";
import { UploadRing } from "./upload-ring";
import { useMediaPlayback } from "./use-media-playback";
import { useVoiceBars } from "./use-voice-bars";

const RATE = new Intl.NumberFormat("ru-RU");

/** Дорожка голоса. Настоящий ползунок лежит поверх неё: перемотка работает пальцем, мышью и с клавиатуры. */
function VoiceTrack({
  bars,
  at,
  length,
  onDark,
  onSeek,
}: {
  bars: number[];
  at: number;
  length: number;
  onDark: boolean;
  onSeek: (second: number) => void;
}) {
  const progress = length > 0 ? Math.min(1, at / length) : 0;
  return (
    <span className="relative flex h-8 min-w-0 flex-1 items-end gap-0.5 rounded-md py-1 focus-within:ring-2 focus-within:ring-ring">
      {bars.map((height, index) => (
        <span
          key={index}
          aria-hidden="true"
          className={cn(
            "w-0.5 rounded-full",
            onDark ? "bg-primary-foreground" : "bg-foreground",
            index / bars.length < progress ? "opacity-100" : "opacity-40",
          )}
          style={{ height: `${height}%`, minHeight: 2 }}
        />
      ))}
      <input
        type="range"
        min={0}
        max={Math.max(length, 0.1)}
        step={0.1}
        value={Math.min(at, length)}
        onChange={(event) => onSeek(Number(event.target.value))}
        aria-label="Перемотка"
        aria-valuetext={`${duration(at)} из ${duration(length)}`}
        className="absolute inset-0 size-full cursor-pointer touch-none opacity-0"
      />
    </span>
  );
}

/** A Telegram-like player: play/pause, a waveform to seek, the remaining time and the speed. */
export function AudioPlayer({
  url,
  seconds,
  onDark,
  uploadProgress = null,
  messageId,
  waveform,
}: {
  messageId?: string;
  waveform?: number[];
  url: string;
  seconds: number;
  onDark: boolean;
  /** Доля отправленных байтов; null — запись уже на сервере. */
  uploadProgress?: number | null;
}) {
  const audio = useRef<HTMLAudioElement>(null);
  const { playing, at, length, toggle, seek, events } = useMediaPlayback(audio, seconds, messageId);
  const bars = useVoiceBars(waveform, messageId, url);
  const rate = usePlaybackRate((state) => state.rate);
  const started = playing || at > 0;

  return (
    <div className="flex min-w-56 items-center gap-2.5">
      {uploadProgress === null ? (
        <button
          type="button"
          onClick={toggle}
          aria-label={playing ? "Пауза" : "Воспроизвести"}
          className={cn(
            "flex size-10 shrink-0 items-center justify-center rounded-full transition-opacity hover:opacity-85 focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
            onDark ? "bg-primary-foreground text-primary" : "bg-foreground text-background",
          )}
        >
          {playing ? (
            <Pause className="size-4" aria-hidden="true" />
          ) : (
            <Play className="size-4 ps-0.5" aria-hidden="true" />
          )}
        </button>
      ) : (
        <UploadRing progress={uploadProgress} label="Загрузка голосового сообщения" className="size-10" />
      )}
      <VoiceTrack bars={bars} at={at} length={length} onDark={onDark} onSeek={seek} />
      <span className="flex w-9 shrink-0 flex-col items-center gap-0.5 text-xs tabular-nums">
        <span className={onDark ? "text-primary-foreground/80" : "text-muted-foreground"}>
          {duration(started ? length - at : length)}
        </span>
        {started ? (
          <button
            type="button"
            onClick={nextRate}
            aria-label={`Скорость: ${RATE.format(rate)}. Изменить`}
            className={cn(
              "min-h-6 w-full rounded-full font-medium text-[11px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              onDark ? "bg-primary-foreground/15 hover:bg-primary-foreground/25" : "bg-muted hover:bg-muted/70",
            )}
          >
            {RATE.format(rate)}×
          </button>
        ) : null}
      </span>
      <audio ref={audio} src={url} preload="metadata" className="hidden" {...events} />
    </div>
  );
}
