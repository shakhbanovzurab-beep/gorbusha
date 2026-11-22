import { useEffect, useRef } from "react";

import { MAX_RECORDING_SECONDS } from "./use-recorder";

/** Sends a voice message or video note automatically when it reaches the two-minute cap. */
export function useRecordingLimit(recording: boolean, finish: () => void) {
  const finishRef = useRef(finish);

  useEffect(() => {
    finishRef.current = finish;
  }, [finish]);

  useEffect(() => {
    if (!recording) return;
    const timeout = window.setTimeout(() => finishRef.current(), MAX_RECORDING_SECONDS * 1000);
    return () => window.clearTimeout(timeout);
  }, [recording]);
}
