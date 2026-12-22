import { KEY_EMOJI } from "../domain/call-emoji";

/**
 * Ключ звонка. Медиа шифрует DTLS-SRTP между двумя браузерами, а отпечатки сертификатов едут в SDP через
 * сервер. Подменивший их сервер встал бы посередине, поэтому обе стороны выводят из отпечатков одни и те же
 * эмодзи. Четыре эмодзи — 24 бита, и подобрать под них свой сертификат заранее можно было бы перебором. Поэтому
 * звонящий сначала связывает себя хешем случайного числа, собеседник отвечает своим числом, и лишь затем
 * звонящий раскрывает первое по каналу данных звонка: у посередине стоящего одна попытка из 2^24.
 */
const SHOWN = 4;
const FINGERPRINT = /^a=fingerprint:(\S+) ([0-9A-Fa-f:]+)\s*$/gm;

/** The DTLS fingerprints an SDP announces, normalised, each once. */
export function fingerprintsOf(sdp: string): string {
  const all = Array.from(sdp.matchAll(FINGERPRINT), (match) => `${match[1].toLowerCase()} ${match[2].toUpperCase()}`);
  return [...new Set(all)].join(",");
}

const hexOf = (bytes: Uint8Array) => Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");

export const randomHex = (bytes: number) => hexOf(crypto.getRandomValues(new Uint8Array(bytes)));

async function sha256(text: string): Promise<Uint8Array> {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
}

/** Обязательство звонящего: по нему нельзя узнать число, но число нельзя и поменять потом. */
export async function commitmentTo(callerSdp: string, callerNonce: string): Promise<string> {
  return hexOf(await sha256(`${fingerprintsOf(callerSdp)}|${callerNonce}`));
}

export interface KeyParts {
  callerSdp: string;
  calleeSdp: string;
  callerNonce: string;
  calleeNonce: string;
}

/** The emoji both sides see, or null when an SDP has no fingerprint. */
export async function callKeyEmoji(parts: KeyParts): Promise<string[] | null> {
  const [caller, callee] = [fingerprintsOf(parts.callerSdp), fingerprintsOf(parts.calleeSdp)];
  if (caller === "" || callee === "") return null;
  const digest = await sha256([caller, callee, parts.callerNonce, parts.calleeNonce].join("|"));
  // 64 символа — 6 бит на эмодзи; берём по байту на эмодзи, младшие 6 бит.
  return Array.from(digest.slice(0, SHOWN), (byte) => KEY_EMOJI[byte % KEY_EMOJI.length]);
}

/** Раскрытое число проверяется по обязательству из приглашения; подмена обрывает звонок. */
export async function keepsPromise(commit: string, callerSdp: string, callerNonce: string): Promise<boolean> {
  return (await commitmentTo(callerSdp, callerNonce)) === commit;
}
