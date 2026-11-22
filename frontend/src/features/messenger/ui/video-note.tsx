import { useRef, useState } from "react";

import { Pause, Play } from "lucide-react";

import { duration } from "./format";

/** A circular video message: tap to play or pause, with the length in a badge. */
export function VideoNote({ url, seconds }: { url: string; seconds: number }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);

  const toggle = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) void video.play();
    else video.pause();
  };

  return (
    <button
      type="button"
      onClick={toggle}
      className="relative size-44 overflow-hidden rounded-full bg-black ring-2 ring-border"
      aria-label="Видеосообщение"
    >
      <video
        ref={videoRef}
        src={url}
        playsInline
        loop
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        className="size-full object-cover"
      />
      <span className="pointer-events-none absolute inset-0 flex items-center justify-center">
        <span className="flex size-12 items-center justify-center rounded-full bg-black/45 text-white backdrop-blur-sm">
          {playing ? <Pause className="size-5" /> : <Play className="size-5 ps-0.5" />}
        </span>
      </span>
      <span className="absolute bottom-2 left-1/2 -translate-x-1/2 rounded-full bg-black/55 px-2 py-0.5 text-white text-xs tabular-nums">
        {duration(seconds)}
      </span>
    </button>
  );
}
