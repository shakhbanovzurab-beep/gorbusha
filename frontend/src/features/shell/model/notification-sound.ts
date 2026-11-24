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
 * The cabinet's notification: a soft "чпок" — a short pitch drop with a quiet low body.
 * It is deliberately dry and quiet, so a counter can ring without startling anyone.
 */
export function playNotificationSound(): void {
  const ctx = audioContext();
  if (ctx === null || ctx.state !== "running") return;
  const now = ctx.currentTime;
  if (now - lastPlayed < 0.8) return;
  lastPlayed = now;

  const master = ctx.createGain();
  master.gain.value = 0.14;
  master.connect(ctx.destination);

  const filter = ctx.createBiquadFilter();
  filter.type = "lowpass";
  filter.frequency.setValueAtTime(2200, now);
  filter.frequency.exponentialRampToValueAtTime(700, now + 0.18);
  filter.Q.value = 0.9;
  filter.connect(master);

  // The body: a quick fall from a rounded click into a low, soft thump.
  for (const [from, to, length, volume] of [
    [640, 180, 0.17, 0.9],
    [320, 92, 0.13, 0.45],
  ] as const) {
    const oscillator = ctx.createOscillator();
    oscillator.type = "sine";
    oscillator.frequency.setValueAtTime(from, now);
    oscillator.frequency.exponentialRampToValueAtTime(to, now + length);
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(volume, now + 0.006);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + length);
    oscillator.connect(gain);
    gain.connect(filter);
    oscillator.start(now);
    oscillator.stop(now + length + 0.02);
  }

  // The "ч": a tiny filtered noise transient, almost inaudible, that gives the pop its edge.
  const samples = Math.max(1, Math.floor(ctx.sampleRate * 0.018));
  const buffer = ctx.createBuffer(1, samples, ctx.sampleRate);
  const data = buffer.getChannelData(0);
  for (let index = 0; index < samples; index += 1) {
    data[index] = (Math.random() * 2 - 1) * (1 - index / samples) ** 3;
  }
  const noise = ctx.createBufferSource();
  noise.buffer = buffer;
  const highpass = ctx.createBiquadFilter();
  highpass.type = "highpass";
  highpass.frequency.value = 900;
  const noiseGain = ctx.createGain();
  noiseGain.gain.value = 0.035;
  noise.connect(highpass);
  highpass.connect(noiseGain);
  noiseGain.connect(master);
  noise.start(now);
}
