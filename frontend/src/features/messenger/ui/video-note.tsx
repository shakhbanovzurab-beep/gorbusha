// biome-ignore-all lint/a11y/useMediaCaption: видеосообщение расшифровывается кнопкой «→A», встроенной дорожки субтитров нет.
import { useRef } from "react";

import { cn } from "cn";
import { Play } from "lucide-react";

import { duration } from "./format";
import { UploadRing } from "./upload-ring";
import { useMediaPlayback } from "./use-media-playback";

const RADIUS = 49;
const LENGTH = 2 * Math.PI * RADIUS;

/** Ход воспроизведения по краю кружка. */
function PlayedRing({ share }: { share: number }) {
  return (
    <svg viewBox="0 0 100 100" className="pointer-events-none absolute inset-0 size-full -rotate-90" aria-hidden="true">
      <circle
        cx="50"
        cy="50"
        r={RADIUS}
        fill="none"
        stroke="white"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeDasharray={LENGTH}
        strokeDashoffset={LENGTH * (1 - share)}
      />
    </svg>
  );
}

/** A circular video message: tap to play or pause, with the length in a badge. */
export function VideoNote({
  url,
  seconds,
  uploadProgress = null,
  mine = false,
  messageId,
  onPlayingChange,
}: {
  messageId?: string;
  url: string;
  seconds: number;
  /** Доля отправленных байтов; null — запись уже на сервере. */
  uploadProgress?: number | null;
  /** The note is on the right of the chat: it grows leftwards, never past the edge. */
  mine?: boolean;
  /** Сообщает о начале, паузе и конце воспроизведения; кнопка расшифровки в этот момент скрыта. */
  onPlayingChange?: (playing: boolean) => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const { playing, at, length, toggle, events } = useMediaPlayback(video, seconds, messageId);
  const uploading = uploadProgress !== null;
  const label = uploading ? "Видеосообщение загружается" : `Видеосообщение, ${duration(seconds)}`;

  return (
    <button
      type="button"
      onClick={uploading ? undefined : toggle}
      aria-pressed={playing}
      aria-label={label}
      className={cn(
        // Пока кружок играет, он вырастает в полтора раза, рисуется поверх соседних сообщений
        // и растёт в сторону чата: своё — влево, чужое — вправо, не выходя за край.
        "relative z-0 size-44 overflow-hidden rounded-full bg-black ring-2 ring-border focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-ring",
        "transition-transform duration-300 ease-out motion-reduce:transition-none",
        playing && "z-20 scale-140",
        mine ? "origin-right" : "origin-left",
      )}
    >
      <video
        ref={video}
        // #t — браузер грузит начало и показывает первый кадр как превью, а не чёрный круг.
        src={url ? `${url}#t=0.001` : url}
        preload="metadata"
        playsInline
        {...events}
        onPlay={(event) => {
          events.onPlay?.(event);
          onPlayingChange?.(true);
        }}
        onPause={(event) => {
          events.onPause?.(event);
          onPlayingChange?.(false);
        }}
        className="size-full object-cover"
      />
      {playing ? <PlayedRing share={length > 0 ? at / length : 0} /> : null}
      {playing ? null : (
        <span className="pointer-events-none absolute inset-0 flex items-center justify-center">
          {uploading ? (
            <UploadRing
              progress={uploadProgress}
              label={label}
              className="size-14 rounded-full bg-black/55 text-white"
            />
          ) : (
            <span className="flex size-12 items-center justify-center rounded-full bg-black/45 text-white">
              <Play className="size-5 ps-0.5" aria-hidden="true" />
            </span>
          )}
        </span>
      )}
      <span className="absolute bottom-2 left-1/2 -translate-x-1/2 rounded-full bg-black/55 px-2 py-0.5 text-white text-xs tabular-nums">
        {duration(playing ? length - at : seconds)}
      </span>
    </button>
  );
}
