let context: AudioContext | null = null;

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

/** Called from a real gesture so the ring is allowed to start later. */
export function unlockRinging(): void {
  const ctx = audioContext();
  if (ctx !== null && ctx.state === "suspended") void ctx.resume();
}

function tone(now: number, frequency: number, length: number, volume: number): void {
  const ctx = audioContext();
  if (ctx === null) return;
  const oscillator = ctx.createOscillator();
  oscillator.type = "sine";
  oscillator.frequency.value = frequency;
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0.0001, now);
  gain.gain.exponentialRampToValueAtTime(volume, now + 0.02);
  gain.gain.setValueAtTime(volume, now + length - 0.05);
  gain.gain.exponentialRampToValueAtTime(0.0001, now + length);
  oscillator.connect(gain);
  gain.connect(ctx.destination);
  oscillator.start(now);
  oscillator.stop(now + length + 0.02);
}

/** The incoming ring: two short notes, repeating. */
export function startRinging(): () => void {
  const ctx = audioContext();
  if (ctx !== null && ctx.state === "suspended") void ctx.resume();
  let stopped = false;
  const ring = () => {
    if (stopped || ctx === null) return;
    tone(ctx.currentTime, 880, 0.34, 0.07);
    window.setTimeout(() => {
      if (!stopped && ctx !== null) tone(ctx.currentTime, 1174.66, 0.34, 0.07);
    }, 180);
  };
  ring();
  const timer = window.setInterval(ring, 2_600);
  return () => {
    stopped = true;
    window.clearInterval(timer);
  };
}

/** The caller's ringback: a long, quiet 425 Hz tone every three seconds. */
export function startRingback(): () => void {
  const ctx = audioContext();
  if (ctx !== null && ctx.state === "suspended") void ctx.resume();
  let stopped = false;
  const ring = () => {
    if (!stopped && ctx !== null) tone(ctx.currentTime, 425, 0.9, 0.035);
  };
  ring();
  const timer = window.setInterval(ring, 3_000);
  return () => {
    stopped = true;
    window.clearInterval(timer);
  };
}
