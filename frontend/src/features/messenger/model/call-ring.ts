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

function beep(now: number, frequency: number): void {
  const ctx = audioContext();
  if (ctx === null) return;
  const oscillator = ctx.createOscillator();
  oscillator.type = "sine";
  oscillator.frequency.value = frequency;
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0.0001, now);
  gain.gain.exponentialRampToValueAtTime(0.08, now + 0.02);
  gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.35);
  oscillator.connect(gain);
  gain.connect(ctx.destination);
  oscillator.start(now);
  oscillator.stop(now + 0.4);
}

/** A quiet repeating ring for an incoming call; returns the stop function. */
export function startRinging(): () => void {
  const ctx = audioContext();
  if (ctx !== null && ctx.state === "suspended") void ctx.resume();
  let stopped = false;
  const ring = () => {
    if (stopped || ctx === null) return;
    beep(ctx.currentTime, 880);
    window.setTimeout(() => {
      if (!stopped && ctx !== null) beep(ctx.currentTime, 1174.66);
    }, 180);
  };
  ring();
  const timer = window.setInterval(ring, 2_600);
  return () => {
    stopped = true;
    window.clearInterval(timer);
  };
}
