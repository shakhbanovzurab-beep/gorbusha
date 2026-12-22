import { useEffect, useState } from "react";

const BARS = 48;
const EVERY_MS = 70;
const QUIET = 0.06;

/** Громкость голоса сейчас, 0..1. */
function levelOf(samples: Uint8Array): number {
  let sum = 0;
  for (const value of samples) sum += ((value - 128) / 128) ** 2;
  return Math.min(1, Math.max(QUIET, Math.sqrt(sum / samples.length) * 4.5));
}

/**
 * Живая дорожка микрофона. Состояние — здесь, а не в поле ввода: четырнадцать обновлений в секунду
 * перерисовывают только её.
 */
export function RecordingWave({ stream, paused }: { stream: MediaStream; paused: boolean }) {
  const [levels, setLevels] = useState(() => Array.from({ length: BARS }, () => QUIET));

  useEffect(() => {
    if (paused) return;
    const context = new AudioContext();
    const analyser = context.createAnalyser();
    analyser.fftSize = 256;
    context.createMediaStreamSource(stream).connect(analyser);
    const samples = new Uint8Array(analyser.fftSize);
    const timer = window.setInterval(() => {
      analyser.getByteTimeDomainData(samples);
      setLevels((now) => [...now.slice(1), levelOf(samples)]);
    }, EVERY_MS);
    return () => {
      window.clearInterval(timer);
      void context.close();
    };
  }, [stream, paused]);

  return (
    <span className="flex h-8 min-w-0 flex-1 items-center gap-0.5 overflow-hidden" aria-hidden="true">
      {levels.map((level, index) => (
        <span
          key={index}
          className="h-full min-w-0 flex-1 origin-center rounded-full bg-primary"
          style={{ transform: `scaleY(${level})` }}
        />
      ))}
    </span>
  );
}
