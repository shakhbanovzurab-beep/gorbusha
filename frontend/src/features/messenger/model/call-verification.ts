import { create } from "zustand";

/**
 * The call's emoji key. WebRTC encrypts media with DTLS-SRTP between the two browsers; each
 * browser checks the peer's certificate against the fingerprint in the peer's SDP. The SDP
 * travels through the server, so a server that swapped fingerprints could sit in the middle.
 * Both sides hash the two fingerprints in one order and show the same emoji only when nobody
 * swapped them: reading them aloud verifies the call is end-to-end encrypted.
 */
const KEY_EMOJI = [
  "🐶",
  "🐱",
  "🐭",
  "🐹",
  "🐰",
  "🦊",
  "🐻",
  "🐼",
  "🐨",
  "🐯",
  "🦁",
  "🐮",
  "🐷",
  "🐸",
  "🐵",
  "🐔",
  "🐧",
  "🐦",
  "🦆",
  "🦉",
  "🐺",
  "🐴",
  "🦄",
  "🐝",
  "🦋",
  "🐌",
  "🐞",
  "🐢",
  "🐍",
  "🐙",
  "🦀",
  "🐬",
  "🐳",
  "🦈",
  "🐊",
  "🦒",
  "🐘",
  "🦔",
  "🌵",
  "🌲",
  "🍄",
  "🌻",
  "🌙",
  "⭐",
  "🔥",
  "🌈",
  "❄️",
  "☂️",
  "🍎",
  "🍋",
  "🍌",
  "🍉",
  "🍇",
  "🍓",
  "🥕",
  "🌽",
  "🍕",
  "🍩",
  "⚽",
  "🏀",
  "🎸",
  "🚀",
  "⏰",
  "🔑",
] as const;
const SHOWN = 4;
const FINGERPRINT = /^a=fingerprint:(\S+) ([0-9A-Fa-f:]+)\s*$/gm;

/** The DTLS fingerprints an SDP announces, normalised. */
export function fingerprintsOf(sdp: string): string[] {
  return Array.from(sdp.matchAll(FINGERPRINT), (match) => `${match[1].toLowerCase()} ${match[2].toUpperCase()}`);
}

/** The emoji both sides see for this pair of SDPs, or null when one has no fingerprint. */
export async function callKeyEmoji(localSdp: string, remoteSdp: string): Promise<string[] | null> {
  const local = fingerprintsOf(localSdp);
  const remote = fingerprintsOf(remoteSdp);
  if (local.length === 0 || remote.length === 0) return null;
  const pair = [local.join(","), remote.join(",")].toSorted().join("|");
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(pair)));
  // 64 символа — 6 бит на эмодзи; берём по байту на эмодзи, младшие 6 бит.
  return Array.from(digest.slice(0, SHOWN), (byte) => KEY_EMOJI[byte % KEY_EMOJI.length]);
}

interface CallKey {
  callId: string | null;
  emoji: string[] | null;
}

export const useCallKey = create<CallKey>(() => ({ callId: null, emoji: null }));

/** Compute the key once the connection is up; a later call's result never shows on this one. */
export async function verifyCall(connection: RTCPeerConnection, callId: string | null): Promise<void> {
  const local = connection.currentLocalDescription?.sdp ?? connection.localDescription?.sdp ?? "";
  const remote = connection.currentRemoteDescription?.sdp ?? connection.remoteDescription?.sdp ?? "";
  const emoji = await callKeyEmoji(local, remote);
  useCallKey.setState({ callId, emoji });
}

export function forgetCallKey(): void {
  useCallKey.setState({ callId: null, emoji: null });
}
