import { useMemo, useRef, useState } from "react";

import { cn } from "cn";
import { Pause, Play } from "lucide-react";

import { duration } from "./format";
import { useMediaPlayback } from "./use-media-playback";

/** A Telegram-like player: play/pause, a waveform to seek, and the remaining time. */
export function AudioPlayer({
  url,
  seconds,
  onDark,
  uploading = false,
  uploadProgress = 0,
  messageId,
}: {
  messageId?: string;
  url: string;
  seconds: number;
  onDark: boolean;
  uploading?: boolean;
  uploadProgress?: number;
}) {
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

  const playback = useMediaPlayback(audioRef, messageId);
  const toggle = () => void playback();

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
      {uploading ? (
        <UploadRing progress={uploadProgress} onDark={onDark} />
      ) : (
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
      )}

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
        {uploading
          ? `Загрузка ${Math.round(uploadProgress * 100)}%`
          : duration(playing ? Math.max(0, length - current) : length)}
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

/** The play button's place while the recording uploads: a ring that fills with the sent bytes. */
function UploadRing({ progress, onDark }: { progress: number; onDark: boolean }) {
  const size = 36;
  const radius = 15;
  const circumference = 2 * Math.PI * radius;
  return (
    <span
      className="relative flex size-9 shrink-0 items-center justify-center"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(progress * 100)}
      aria-label="Загрузка голосового сообщения"
    >
      <svg viewBox={`0 0 ${size} ${size}`} className="absolute inset-0 size-full -rotate-90" aria-hidden="true">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="2.5"
          className={onDark ? "text-primary-foreground/25" : "text-muted-foreground/30"}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - progress)}
          className={onDark ? "text-primary-foreground" : "text-foreground"}
        />
      </svg>
      <span className="font-medium text-[10px] tabular-nums">{Math.round(progress * 100)}</span>
    </span>
  );
}
