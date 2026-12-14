import { WAVEFORM_BARS, waveformOf } from "../domain/waveform";

// Посчитанные формы по адресу файла: один раз на вкладку, не на каждый показ пузыря.
const computed = new Map<string, Promise<number[] | null>>();
let context: AudioContext | null = null;

async function decode(bytes: ArrayBuffer): Promise<number[] | null> {
  context ??= new AudioContext();
  try {
    const audio = await context.decodeAudioData(bytes);
    return waveformOf(audio.getChannelData(0), WAVEFORM_BARS);
  } catch {
    // Браузер не разобрал формат: пузырь остаётся с ровной дорожкой.
    return null;
  }
}

/** The waveform of a recording just made, before it is sent. */
export async function recordingWaveform(blob: Blob): Promise<number[] | null> {
  return decode(await blob.arrayBuffer());
}

/** The waveform of a stored voice message that came without one: read from its file once. */
export function storedWaveform(key: string, url: string): Promise<number[] | null> {
  let found = computed.get(key);
  if (!found) {
    found = fetch(url, { credentials: "omit" })
      .then((response) => (response.ok ? response.arrayBuffer() : null))
      .then((bytes) => (bytes ? decode(bytes) : null))
      .catch(() => null)
      .then((bars) => {
        // Не вышло — в следующий раз попробуем снова (например, со свежей ссылкой).
        if (bars === null) computed.delete(key);
        return bars;
      });
    computed.set(key, found);
  }
  return found;
}
