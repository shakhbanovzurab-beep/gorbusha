/** Pure rules of browser push notifications: safe links, VAPID key decoding and states. */

export const NOTIFICATION_CATEGORIES = ["messages", "calls", "orders", "support", "announcements"] as const;
export type NotificationCategory = (typeof NOTIFICATION_CATEGORIES)[number];

export type PushBrowserState = "unsupported" | "denied" | "available" | "subscribed" | "unconfigured";

const SAFE_PATHS = ["/app", "/store", "/admin"] as const;

function hasControl(value: string): boolean {
  for (let index = 0; index < value.length; index += 1) {
    const code = value.charCodeAt(index);
    if (code < 32 || code === 127) return true;
  }
  return false;
}

/** Only a path of the cabinet, never another origin or a traversal. */
export function isSafeNotificationPath(value: string): boolean {
  const text = value.trim();
  if (!text || text.length > 512 || hasControl(text)) return false;
  let parsed: URL;
  try {
    parsed = new URL(text, "https://gorbusha.local");
  } catch {
    return false;
  }
  if (parsed.origin !== "https://gorbusha.local" || parsed.hash) return false;
  let path: string;
  try {
    path = decodeURIComponent(parsed.pathname);
  } catch {
    return false;
  }
  if (path.includes("\\") || path.split("/").some((part) => part === "." || part === "..")) return false;
  return SAFE_PATHS.some((prefix) => path === prefix || path.startsWith(`${prefix}/`));
}

/** A base64url VAPID public key as the bytes PushManager expects. */
export function decodeVapidPublicKey(key: string): Uint8Array<ArrayBuffer> {
  const normalized = key.trim().replaceAll("-", "+").replaceAll("_", "/");
  if (!normalized || !/^[A-Za-z0-9+/]+={0,2}$/.test(normalized)) {
    throw new Error("invalid VAPID public key");
  }
  const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, "=");
  const raw = atob(padded);
  const buffer = new ArrayBuffer(raw.length);
  const bytes = new Uint8Array(buffer);
  for (let index = 0; index < raw.length; index += 1) bytes[index] = raw.charCodeAt(index);
  return bytes;
}

export function pushStateOf(input: {
  supported: boolean;
  permission: NotificationPermission | "unsupported";
  subscribed: boolean;
  serverEnabled: boolean;
  publicKey: string | null;
}): PushBrowserState {
  if (!input.supported || input.permission === "unsupported") return "unsupported";
  if (!input.serverEnabled || !input.publicKey) return "unconfigured";
  if (input.permission === "denied") return "denied";
  if (input.subscribed && input.permission === "granted") return "subscribed";
  return "available";
}
