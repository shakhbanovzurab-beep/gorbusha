import { useEffect, useState } from "react";

import { WAVEFORM_BARS, WAVEFORM_TOP } from "../domain/waveform";
import { storedWaveform } from "../model/waveform";

// Пока форма неизвестна — ровная тихая дорожка, а не придуманные столбики.
const QUIET = Array.from({ length: WAVEFORM_BARS }, () => 2);

/**
 * The heights (in %) of a voice message's bars: its own waveform; for an older message
 * without one, read once from its file; until then a flat quiet line.
 */
export function useVoiceBars(waveform: number[] | undefined, messageId: string | undefined, url: string): number[] {
  const [read, setRead] = useState<{ key: string; bars: number[] } | null>(null);
  const key = messageId ?? "";
  const needsReading = !waveform && key !== "" && url.startsWith("http");

  useEffect(() => {
    if (!needsReading) return;
    let alive = true;
    void storedWaveform(key, url).then((bars) => {
      if (alive && bars) setRead({ key, bars });
    });
    return () => {
      alive = false;
    };
  }, [needsReading, key, url]);

  const bars = waveform ?? (read?.key === key ? read.bars : null) ?? QUIET;
  return bars.map((bar) => 12 + (bar / WAVEFORM_TOP) * 88);
}
