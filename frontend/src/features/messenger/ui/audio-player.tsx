import { useMemo, useRef, useState } from "react";

import { cn } from "cn";
import { Pause, Play } from "lucide-react";

import { duration } from "./format";

/** A Telegram-like player: play/pause, a waveform to seek, and the remaining time. */
export function AudioPlayer({ url, seconds, onDark }: { url: string; seconds: number; onDark: boolean }) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [current, setCurrent] = useState(0);
  // Фактическая длительность из метаданных может уточнить известную длительность записи.
  const [loaded, setLoaded] = useState(0);
  const bars = useMemo(
    () => Array.from({ length: 34 }, (_, index) => 24 + ((index * 37 + url.length * 13) % 70)),
    [url.length],
  );
  const length = Number.isFinite(loaded) && loaded > 0 ? loaded : seconds;
  const progress = length > 0 ? Math.min(1, current / length) : 0;

  const toggle = () => {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) void audio.play();
    else audio.pause();
  };

  const seek = (event: React.MouseEvent<HTMLSpanElement>) => {
    const audio = audioRef.current;
    if (!audio) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
    audio.currentTime = ratio * length;
    setCurrent(audio.currentTime);
  };

  return (
    <div className="flex min-w-56 items-center gap-2.5">
      <button
        type="button"
        onClick={toggle}
        className={cn(
          "flex size-9 shrink-0 items-center justify-center rounded-full transition-colors",
          onDark ? "bg-primary-foreground text-primary" : "bg-foreground text-background",
        )}
        aria-label={playing ? "Пауза" : "Воспроизвести"}
      >
        {playing ? <Pause className="size-4" /> : <Play className="size-4 ps-0.5" />}
      </button>

      <span className="flex h-8 flex-1 cursor-pointer items-end gap-0.5 py-1" onClick={seek} aria-hidden="true">
        {bars.map((height, index) => {
          const passed = index / bars.length <= progress;
          return (
            <span
              key={index}
              className={cn(
                "w-0.5 rounded-full",
                onDark ? "bg-primary-foreground" : "bg-foreground",
                passed ? "opacity-100" : "opacity-40",
              )}
              style={{ height: `${height}%`, minHeight: 3 }}
            />
          );
        })}
      </span>

      <span
        className={cn("shrink-0 text-xs tabular-nums", onDark ? "text-primary-foreground/80" : "text-muted-foreground")}
      >
        {duration(playing ? Math.max(0, length - current) : length)}
      </span>

      <audio
        ref={audioRef}
        src={url}
        preload="metadata"
        onLoadedMetadata={(event) => setLoaded(event.currentTarget.duration)}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => {
          setPlaying(false);
          setCurrent(0);
        }}
        onTimeUpdate={(event) => setCurrent(event.currentTarget.currentTime)}
        className="hidden"
      />
    </div>
  );
}
