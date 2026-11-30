"use client";

import { RecordedBar, RecordingBar } from "./recording-bar";
import { MAX_RECORDING_SECONDS, type RecordingMode } from "./use-recorder";

export interface RecordedTake {
  blob: Blob;
  seconds: number;
  mode: RecordingMode;
  levels: number[];
}

/** A finished recording waiting for the person to send, drop or record it again. */
export function RecordedComposer({
  recorded,
  onDiscard,
  onRerecord,
  onSend,
}: {
  recorded: RecordedTake;
  onDiscard: () => void;
  onRerecord: () => void;
  onSend: () => void;
}) {
  return (
    <div className="border-t bg-background p-3">
      <RecordedBar
        seconds={recorded.seconds}
        levels={recorded.levels}
        atLimit={recorded.seconds >= MAX_RECORDING_SECONDS}
        onDiscard={onDiscard}
        onRerecord={onRerecord}
        onSend={onSend}
      />
    </div>
  );
}

/** The composer replaced by the live recording bar. */
export function RecordingComposer({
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
    <div className="border-t bg-background p-3">
      <RecordingBar mode={mode} seconds={seconds} stream={stream} levels={levels} onCancel={onCancel} onSend={onSend} />
    </div>
  );
}
