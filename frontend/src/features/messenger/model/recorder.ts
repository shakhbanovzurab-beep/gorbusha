export type RecordingMode = "voice" | "video";

/** The longest voice message or video note the composer records. */
export const MAX_RECORDING_SECONDS = 120;

/** Готовая запись, которую ещё можно прослушать, отправить или выбросить. */
export interface Take {
  mode: RecordingMode;
  blob: Blob;
  seconds: number;
}

// Сначала MP4 с AAC/H.264 — его играют и Chrome, и Safari, и iPhone; где браузер так не пишет,
// Chrome и Firefox пишут WebM, а Safari — свой MP4.
const MIME_TYPES: Record<RecordingMode, string[]> = {
  voice: ["audio/mp4;codecs=mp4a.40.2", "audio/webm;codecs=opus", "audio/webm", "audio/mp4"],
  video: [
    "video/mp4;codecs=avc1.42E01E,mp4a.40.2",
    "video/webm;codecs=vp9,opus",
    "video/webm;codecs=vp8,opus",
    "video/webm",
    "video/mp4",
  ],
};
// Речь и кружок пишутся с умеренным битрейтом: двухминутный кружок — десятки мегабайт, а не сотни.
const BITRATES: Record<RecordingMode, MediaRecorderOptions> = {
  voice: { audioBitsPerSecond: 48_000 },
  video: { audioBitsPerSecond: 64_000, videoBitsPerSecond: 1_500_000 },
};
const VOICE: MediaTrackConstraints = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
const NOTE: MediaTrackConstraints = { facingMode: "user", width: { ideal: 480 }, height: { ideal: 480 } };
const CHUNK_MS = 200;

/** Счётчик длительности записи: паузы в неё не входят. */
export class Stopwatch {
  private before = 0;
  private since: number | null = null;

  constructor(private readonly now: () => number = Date.now) {}

  run(): void {
    this.since ??= this.now();
  }

  pause(): void {
    this.before = this.milliseconds;
    this.since = null;
  }

  get milliseconds(): number {
    return this.before + (this.since === null ? 0 : this.now() - this.since);
  }
}

/** Одна запись голоса или кружка: от открытия микрофона до готового файла. */
export class Recording {
  private readonly recorder: MediaRecorder;
  private readonly chunks: Blob[] = [];
  private readonly watch = new Stopwatch();

  private constructor(
    readonly mode: RecordingMode,
    readonly stream: MediaStream,
    /** Микрофон отобрали: звонок, другая программа, выдернутый провод. */
    interrupted: () => void,
  ) {
    const mimeType = MIME_TYPES[mode].find((type) => MediaRecorder.isTypeSupported(type));
    this.recorder = new MediaRecorder(stream, { ...BITRATES[mode], ...(mimeType ? { mimeType } : {}) });
    this.recorder.ondataavailable = (event) => {
      if (event.data.size > 0) this.chunks.push(event.data);
    };
    for (const track of stream.getTracks()) track.onended = interrupted;
    this.recorder.start(CHUNK_MS);
    this.watch.run();
  }

  static async open(mode: RecordingMode, interrupted: () => void): Promise<Recording> {
    const constraints = { audio: VOICE, ...(mode === "video" ? { video: NOTE } : {}) };
    const stream = await navigator.mediaDevices.getUserMedia(constraints);
    try {
      return new Recording(mode, stream, interrupted);
    } catch (error) {
      for (const track of stream.getTracks()) track.stop();
      throw error;
    }
  }

  get seconds(): number {
    return this.watch.milliseconds / 1_000;
  }

  pause(): void {
    if (this.recorder.state !== "recording") return;
    this.recorder.pause();
    this.watch.pause();
  }

  resume(): void {
    if (this.recorder.state !== "paused") return;
    this.recorder.resume();
    this.watch.run();
  }

  /** Закончить; null — микрофон не дал ни одного байта. */
  async finish(): Promise<Take | null> {
    const seconds = Math.max(1, Math.round(this.seconds));
    if (this.recorder.state !== "inactive") {
      await new Promise<void>((resolve) => {
        this.recorder.onstop = () => resolve();
        this.recorder.stop();
      });
    }
    this.release();
    const blob = new Blob(this.chunks, { type: this.recorder.mimeType });
    return blob.size > 0 ? { mode: this.mode, blob, seconds: Math.min(seconds, MAX_RECORDING_SECONDS) } : null;
  }

  cancel(): void {
    this.recorder.ondataavailable = null;
    if (this.recorder.state !== "inactive") this.recorder.stop();
    this.release();
  }

  private release(): void {
    for (const track of this.stream.getTracks()) {
      track.onended = null;
      track.stop();
    }
  }
}

/** Почему запись не началась, словами человека. */
export function recordingErrorText(error: unknown): string {
  if (error instanceof DOMException && error.name === "NotAllowedError")
    return "Разрешите доступ к микрофону и камере в настройках браузера";
  if (error instanceof DOMException && error.name === "NotReadableError")
    return "Микрофон или камера заняты другой программой";
  return "Проверьте, что микрофон и камера подключены";
}
