// biome-ignore-all lint/a11y/useMediaCaption: видеосообщение расшифровывается кнопкой «→A», встроенной дорожки субтитров нет.
import { useRef, useState } from "react";

import { cn } from "cn";
import { Play } from "lucide-react";

import { duration } from "./format";
import { useMediaPlayback } from "./use-media-playback";

/** A circular video message: tap to play or pause, with the length in a badge. */
export function VideoNote({
  url,
  seconds,
  uploading = false,
  progress = 0,
  mine = false,
  messageId,
  onPlayingChange,
}: {
  messageId?: string;
  url: string;
  seconds: number;
  uploading?: boolean;
  progress?: number;
  /** The note is on the right of the chat: it grows leftwards, never past the edge. */
  mine?: boolean;
  /** Сообщает о начале, паузе и конце воспроизведения; кнопка расшифровки в этот момент скрыта. */
  onPlayingChange?: (playing: boolean) => void;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  const updatePlaying = (next: boolean) => {
    setPlaying(next);
    onPlayingChange?.(next);
  };

  const playback = useMediaPlayback(videoRef, messageId);
  const toggle = () => {
    if (!uploading) void playback();
  };

  return (
    <button
      type="button"
      onClick={toggle}
      className={cn(
        // Пока кружок играет, он вырастает в полтора раза, рисуется поверх соседних сообщений
        // и растёт в сторону чата: своё — влево, чужое — вправо, не выходя за край.
        "relative z-0 size-44 overflow-hidden rounded-full bg-black ring-2 ring-border",
        "transition-transform duration-300 ease-out motion-reduce:transition-none",
        playing && !uploading && "z-20 scale-150",
        playing && !uploading && (mine ? "origin-right" : "origin-left"),
      )}
      aria-label={uploading ? "Видеосообщение загружается" : "Видеосообщение"}
    >
      <video
        ref={videoRef}
        // #t — браузер грузит начало и показывает первый кадр как превью, а не чёрный круг.
        src={url ? `${url}#t=0.001` : url}
        preload="metadata"
        playsInline
        onPlay={() => updatePlaying(true)}
        onPause={() => updatePlaying(false)}
        onEnded={(event) => {
          // Досмотрел — кружок сворачивается и встаёт на начало, без повтора по кругу.
          event.currentTarget.currentTime = 0;
          updatePlaying(false);
        }}
        className="size-full object-cover"
      />
      {uploading ? (
        <span className="pointer-events-none absolute inset-0 flex items-center justify-center">
          <UploadRing progress={progress} />
        </span>
      ) : playing ? null : (
        <span className="pointer-events-none absolute inset-0 flex items-center justify-center">
          <span className="flex size-12 items-center justify-center rounded-full bg-black/45 text-white backdrop-blur-sm">
            <Play className="size-5 ps-0.5" />
          </span>
        </span>
      )}
      {playing && !uploading ? null : (
        <span className="absolute bottom-2 left-1/2 -translate-x-1/2 rounded-full bg-black/55 px-2 py-0.5 text-white text-xs tabular-nums">
          {uploading ? `Загрузка ${Math.round(progress * 100)}%` : duration(seconds)}
        </span>
      )}
    </button>
  );
}

/** The ring over the video while its bytes upload. */
function UploadRing({ progress }: { progress: number }) {
  const size = 56;
  const radius = 24;
  const circumference = 2 * Math.PI * radius;
  return (
    <span
      className="flex size-14 items-center justify-center rounded-full bg-black/55 text-white backdrop-blur-sm"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(progress * 100)}
      aria-label="Загрузка видеосообщения"
    >
      <svg viewBox={`0 0 ${size} ${size}`} className="absolute size-14 -rotate-90" aria-hidden="true">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeOpacity="0.3"
          strokeWidth="3"
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="3"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - progress)}
        />
      </svg>
      <span className="relative font-medium text-[11px] tabular-nums">{Math.round(progress * 100)}%</span>
    </span>
  );
}
