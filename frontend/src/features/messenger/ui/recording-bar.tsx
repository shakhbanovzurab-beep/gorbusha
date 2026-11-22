import { useEffect, useRef } from "react";

import { Send, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";

import { duration } from "./format";
import { MAX_RECORDING_SECONDS, type RecordingMode } from "./use-recorder";

/** Replaces the composer while a voice message or a video note is being recorded. */
export function RecordingBar({
  mode,
  seconds,
  stream,
  levels,
  onCancel,
  onSend,
}: {
  mode: RecordingMode;
  seconds: number;
  stream: MediaStream | null;
  levels: number[];
  onCancel: () => void;
  onSend: () => void;
}) {
  return (
    <div className="flex flex-col gap-3">
      {mode === "video" && stream ? <VideoPreview stream={stream} seconds={seconds} /> : null}

      <div className="flex animate-in items-center gap-3 rounded-2xl border bg-background px-2.5 py-2 shadow-xs duration-200 fade-in-0 slide-in-from-bottom-1">
        <Button type="button" variant="ghost" size="icon-sm" onClick={onCancel} aria-label="Отменить запись">
          <Trash2 />
        </Button>

        <RecordingDot />
        <span className="shrink-0 font-medium text-sm tabular-nums">
          {duration(Math.min(seconds, MAX_RECORDING_SECONDS))}
          <span className="font-normal text-muted-foreground"> / {duration(MAX_RECORDING_SECONDS)}</span>
        </span>

        {mode === "voice" ? <Waveform levels={levels} /> : <span className="min-w-0 flex-1" />}

        <Button type="button" size="icon" onClick={onSend} aria-label="Отправить запись">
          <Send />
        </Button>
      </div>
    </div>
  );
}

/** A red dot with the halo Telegram shows while a recording is running. */
function RecordingDot() {
  return (
    <span className="relative flex size-2.5 shrink-0" aria-hidden="true">
      <span className="absolute inline-flex size-full animate-ping rounded-full bg-red-500 opacity-60" />
      <span className="relative inline-flex size-2.5 rounded-full bg-red-500" />
    </span>
  );
}

/** Live microphone levels, drawn as the recording waveform. */
function Waveform({ levels }: { levels: number[] }) {
  return (
    <span className="flex h-8 min-w-0 flex-1 items-center gap-[2px] overflow-hidden" aria-hidden="true">
      {levels.map((level, index) => (
        <span
          key={index}
          className="w-0.5 shrink-0 rounded-full bg-red-500 transition-[height] duration-100 ease-out"
          style={{ height: `${Math.max(8, level * 100)}%`, opacity: 0.45 + Math.min(0.55, level) }}
        />
      ))}
    </span>
  );
}

/** The live camera above the controls, framed by a ring that fills up to the 2-minute limit. */
function VideoPreview({ stream, seconds }: { stream: MediaStream; seconds: number }) {
  const ref = useRef<HTMLVideoElement>(null);
  const circumference = 2 * Math.PI * 22.5;
  const progress = Math.min(1, seconds / MAX_RECORDING_SECONDS);

  useEffect(() => {
    if (ref.current) ref.current.srcObject = stream;
  }, [stream]);

  return (
    <div className="flex justify-center py-1">
      <span className="relative flex size-44 animate-in items-center justify-center duration-200 fade-in-0 zoom-in-75 sm:size-52">
        <video ref={ref} autoPlay muted playsInline className="size-full rounded-full bg-black object-cover" />
        <svg viewBox="0 0 48 48" className="absolute inset-0 size-full -rotate-90 text-red-500" aria-hidden="true">
          <circle cx="24" cy="24" r="22.5" fill="none" stroke="currentColor" strokeOpacity="0.2" strokeWidth="2" />
          <circle
            cx="24"
            cy="24"
            r="22.5"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={circumference * (1 - progress)}
          />
        </svg>
      </span>
    </div>
  );
}
