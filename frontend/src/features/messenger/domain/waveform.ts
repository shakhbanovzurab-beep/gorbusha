/** The bars a voice message draws: 48 values 0..31, the shape the server stores. */
export const WAVEFORM_BARS = 48;
export const WAVEFORM_TOP = 31;

/** Loudness per bar from raw samples: RMS of each slice, scaled so the loudest bar is the top. */
export function waveformOf(samples: Float32Array, bars: number = WAVEFORM_BARS): number[] {
  if (samples.length === 0) return Array.from({ length: bars }, () => 0);
  const size = Math.max(1, Math.floor(samples.length / bars));
  const levels: number[] = [];
  for (let bar = 0; bar < bars; bar++) {
    const start = bar * size;
    const end = Math.min(samples.length, start + size);
    let sum = 0;
    for (let index = start; index < end; index++) sum += samples[index] * samples[index];
    levels.push(end > start ? Math.sqrt(sum / (end - start)) : 0);
  }
  const loudest = Math.max(...levels);
  if (loudest <= 0) return levels.map(() => 0);
  return levels.map((level) => Math.round((level / loudest) * WAVEFORM_TOP));
}

/** A stored waveform from a message body, or null when it is missing or malformed. */
export function waveformFromBody(value: unknown): number[] | null {
  if (!Array.isArray(value) || value.length === 0) return null;
  const bars = value.filter((bar): bar is number => typeof bar === "number" && bar >= 0 && bar <= WAVEFORM_TOP);
  return bars.length === value.length ? bars : null;
}
