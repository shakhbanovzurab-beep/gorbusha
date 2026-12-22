import { type ReactNode, useEffect, useRef, useState } from "react";

import { cn } from "cn";
import { ChevronLeft, Lock, Pause, Play, SendHorizontal, Square, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";

import { MAX_RECORDING_SECONDS, type Recording } from "../model/recorder";
import { duration } from "./format";
import { RecordingWave } from "./recording-wave";
import type { Recorder } from "./use-recorder";

const RADIUS = 48;
const LENGTH = 2 * Math.PI * RADIUS;

function useSeconds(recording: Recording): number {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setSeconds(recording.seconds), 200);
    return () => window.clearInterval(timer);
  }, [recording]);
  return Math.min(seconds, MAX_RECORDING_SECONDS);
}

/** The live camera above the controls, framed by a ring that fills up to the 2-minute limit. */
function CameraPreview({ stream, seconds }: { stream: MediaStream; seconds: number }) {
  const video = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    if (video.current) video.current.srcObject = stream;
  }, [stream]);
  return (
    <div className="relative mx-auto mb-3 size-52">
      <video
        ref={video}
        autoPlay
        muted
        playsInline
        aria-label="Камера"
        className="size-full -scale-x-100 rounded-full bg-black object-cover"
      />
      <svg viewBox="0 0 100 100" className="absolute inset-0 size-full -rotate-90 text-primary" aria-hidden="true">
        <circle
          cx="50"
          cy="50"
          r={RADIUS}
          fill="none"
          stroke="currentColor"
          strokeWidth="3"
          strokeDasharray={LENGTH}
          strokeDashoffset={LENGTH * (1 - seconds / MAX_RECORDING_SECONDS)}
        />
      </svg>
    </div>
  );
}

/** Пока палец держит кнопку: подсказка едет за ним, а замок показывает, куда вести для записи без рук. */
function HoldHints({ toCancel }: { toCancel: number }) {
  return (
    <>
      <span
        className="flex min-w-0 flex-1 items-center justify-center gap-1 truncate text-muted-foreground text-sm"
        style={{ transform: `translateX(${-24 * toCancel}px)`, opacity: 1 - toCancel * 0.7 }}
      >
        <ChevronLeft className="size-4 shrink-0" aria-hidden="true" />
        Влево — отмена
      </span>
      <span className="absolute end-3 bottom-[calc(100%+0.5rem)] flex size-10 items-center justify-center rounded-full border bg-background shadow-md">
        <Lock className="size-4" aria-hidden="true" />
      </span>
    </>
  );
}

/** Закреплённая запись: выбросить, приостановить, прослушать и отправить. */
function LockedControls({ recorder, paused }: { recorder: Recorder; paused: boolean }) {
  return (
    <>
      <Button
        type="button"
        variant="ghost"
        size="icon"
        onClick={paused ? recorder.resume : recorder.pause}
        aria-label={paused ? "Продолжить запись" : "Приостановить запись"}
      >
        {paused ? <Play aria-hidden="true" /> : <Pause aria-hidden="true" />}
      </Button>
      <Button type="button" variant="ghost" size="icon" onClick={recorder.review} aria-label="Остановить и прослушать">
        <Square aria-hidden="true" />
      </Button>
      <Button type="button" size="icon" onClick={recorder.finish} aria-label="Отправить запись">
        <SendHorizontal aria-hidden="true" />
      </Button>
    </>
  );
}

/** Replaces the text field while a voice message or a video note is being recorded. */
export function RecordingBar({
  recorder,
  live,
  toCancel,
}: {
  recorder: Recorder;
  live: Extract<Recorder["state"], { phase: "live" }>;
  toCancel: number;
}) {
  const { recording, locked, paused } = live;
  const seconds = useSeconds(recording);
  let middle: ReactNode = <span className="flex-1" />;
  if (!locked) middle = <HoldHints toCancel={toCancel} />;
  else if (recording.mode === "voice") middle = <RecordingWave stream={recording.stream} paused={paused} />;

  return (
    <div className="min-w-0 flex-1 select-none">
      {recording.mode === "video" ? <CameraPreview stream={recording.stream} seconds={seconds} /> : null}
      <div className="relative flex min-h-11 items-center gap-2 rounded-2xl border bg-background px-1.5">
        {locked ? (
          <Button type="button" variant="ghost" size="icon" onClick={recorder.cancel} aria-label="Удалить запись">
            <Trash2 aria-hidden="true" />
          </Button>
        ) : null}
        <span
          className={cn(
            "ms-2 size-2.5 shrink-0 rounded-full bg-red-600",
            !paused && "animate-pulse motion-reduce:animate-none",
          )}
          aria-hidden="true"
        />
        <span className="shrink-0 font-medium text-sm tabular-nums" role="timer" aria-label="Длительность записи">
          {duration(Math.floor(seconds))}
          {locked ? <span className="text-muted-foreground"> / {duration(MAX_RECORDING_SECONDS)}</span> : null}
        </span>
        {middle}
        {locked ? <LockedControls recorder={recorder} paused={paused} /> : null}
      </div>
    </div>
  );
}
