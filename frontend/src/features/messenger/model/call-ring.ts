let context: AudioContext | null = null;

function audioContext(): AudioContext | null {
  context ??= typeof AudioContext === "undefined" ? null : new AudioContext();
  return context;
}

/** Called from a real gesture so the ring is allowed to start later. */
export function unlockRinging(): void {
  void audioContext()
    ?.resume()
    .catch(() => undefined);
}

function tone(ctx: AudioContext, frequency: number, from: number, length: number, volume: number): void {
  const start = ctx.currentTime + from;
  const oscillator = ctx.createOscillator();
  oscillator.type = "sine";
  oscillator.frequency.value = frequency;
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0.0001, start);
  gain.gain.exponentialRampToValueAtTime(volume, start + 0.02);
  gain.gain.setValueAtTime(volume, start + length - 0.05);
  gain.gain.exponentialRampToValueAtTime(0.0001, start + length);
  oscillator.connect(gain);
  gain.connect(ctx.destination);
  oscillator.start(start);
  oscillator.stop(start + length + 0.02);
}

/** Повторять мелодию, пока не остановят. Браузер может не дать звук до первого нажатия — тогда звонок немой. */
function repeat(play: (ctx: AudioContext) => void, every: number): () => void {
  const ctx = audioContext();
  if (ctx === null) return () => undefined;
  void ctx.resume().catch(() => undefined);
  const ring = () => {
    // Отложенные ноты иначе прозвучали бы разом, когда звук наконец разрешат.
    if (ctx.state === "running") play(ctx);
  };
  ring();
  const timer = setInterval(ring, every);
  return () => clearInterval(timer);
}

function ringAloud(): () => void {
  navigator.vibrate?.([400, 200, 400]);
  const stop = repeat((ctx) => {
    tone(ctx, 880, 0, 0.34, 0.12);
    tone(ctx, 1174.66, 0.18, 0.34, 0.12);
  }, 2_600);
  return () => {
    stop();
    navigator.vibrate?.(0);
  };
}

/**
 * The incoming ring: two short notes, repeating. Открытых вкладок может быть несколько — звонит одна, та, что
 * взяла замок вызова.
 */
export function startRinging(callId: string): () => void {
  if (!navigator.locks) return ringAloud();
  let stopped = false;
  let release: (() => void) | null = null;
  void navigator.locks
    .request(`gorbusha-call-ring:${callId}`, () => {
      if (stopped) return undefined;
      const quiet = ringAloud();
      return new Promise<void>((resolve) => {
        release = () => {
          quiet();
          resolve();
        };
      });
    })
    .catch(() => undefined);
  return () => {
    stopped = true;
    release?.();
  };
}

/** The caller's ringback: a long, quiet 425 Hz tone every three seconds. */
export const startRingback = () => repeat((ctx) => tone(ctx, 425, 0, 0.9, 0.035), 3_000);
