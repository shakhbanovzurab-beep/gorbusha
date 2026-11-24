let context: AudioContext | null = null;
let lastPlayed = 0;

function audioContext(): AudioContext | null {
  if (typeof window === "undefined") return null;
  if (context === null) {
    const Ctor =
      window.AudioContext ?? (window as Window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (Ctor === undefined) return null;
    context = new Ctor();
  }
  return context;
}

/** Opens or resumes the audio device on the first gesture; browsers refuse sound before it. */
export function unlockNotificationSound(): void {
  const ctx = audioContext();
  if (ctx !== null && ctx.state === "suspended") void ctx.resume();
}

/**
 * A Threads-like notification: two short, soft sine notes a fifth apart.
 * No click, no noise, no long tail — just a quiet "doo-doop" that sits under the UI.
 */
export function playNotificationSound(): void {
  const ctx = audioContext();
  if (ctx === null || ctx.state !== "running") return;
  const now = ctx.currentTime;
  if (now - lastPlayed < 0.8) return;
  lastPlayed = now;

  const master = ctx.createGain();
  master.gain.value = 0.085;
  master.connect(ctx.destination);

  const filter = ctx.createBiquadFilter();
  filter.type = "lowpass";
  filter.frequency.value = 4200;
  filter.Q.value = 0.4;
  filter.connect(master);

  for (const [frequency, offset, length, volume] of [
    [659.25, 0, 0.13, 0.8],
    [987.77, 0.065, 0.19, 1],
  ] as const) {
    const oscillator = ctx.createOscillator();
    oscillator.type = "sine";
    oscillator.frequency.value = frequency;
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.0001, now + offset);
    gain.gain.exponentialRampToValueAtTime(volume, now + offset + 0.008);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + offset + length);
    oscillator.connect(gain);
    gain.connect(filter);
    oscillator.start(now + offset);
    oscillator.stop(now + offset + length + 0.02);
  }
}
