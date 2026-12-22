// Проверка ссылок из push-уведомлений: только свой origin и пути кабинетов.
// Тот же список путей проверяет сервер; здесь вторая линия защиты перед openWindow/navigate.
const PATHS = ["/app", "/store", "/admin"];
const TAG = /^[A-Za-z0-9._:-]{0,128}$/;

function hasControl(value) {
  for (let index = 0; index < value.length; index += 1) {
    const code = value.charCodeAt(index);
    if (code < 32 || code === 127) return true;
  }
  return false;
}

function stripControl(value) {
  let result = "";
  for (let index = 0; index < value.length; index += 1) {
    const code = value.charCodeAt(index);
    const whitespace = code === 9 || code === 10 || code === 13;
    if ((code >= 32 && code !== 127) || whitespace) result += value[index];
  }
  return result;
}

export function safeNotificationPath(value, fallback = "/app/dashboard") {
  if (typeof value !== "string") return fallback;
  const text = value.trim();
  if (!text || text.length > 512 || hasControl(text)) return fallback;
  let parsed;
  try {
    parsed = new URL(text, self.location.origin);
  } catch {
    return fallback;
  }
  if (parsed.origin !== self.location.origin || parsed.hash) return fallback;
  let path;
  try {
    path = decodeURIComponent(parsed.pathname);
  } catch {
    return fallback;
  }
  if (path.includes("\\") || path.split("/").some((part) => part === "." || part === "..")) {
    return fallback;
  }
  if (!PATHS.some((prefix) => path === prefix || path.startsWith(`${prefix}/`))) return fallback;
  return parsed.pathname + parsed.search;
}

const CALL_ID = /^[0-9a-f-]{36}$/;
const CALL_PHASES = ["ringing", "missed", "over"];

/** Звонок в push: какой, что с ним и до какого времени он звонит; null — уведомление не о звонке. */
function parseCall(value) {
  if (!value || typeof value !== "object" || !CALL_ID.test(value.id) || !CALL_PHASES.includes(value.phase)) return null;
  const until = Date.parse(value.expires_at);
  return { id: value.id, phase: value.phase, until: Number.isNaN(until) ? null : until };
}

export function parsePushPayload(data) {
  if (!data) return null;
  let source;
  try {
    source = typeof data === "string" ? JSON.parse(data) : data.json();
  } catch {
    return null;
  }
  if (!source || typeof source !== "object") return null;
  const clean = (value, limit) => {
    if (typeof value !== "string") return "";
    const text = stripControl(value).trim();
    return text.slice(0, limit);
  };
  const title = clean(source.title, 80) || "Gorbusha";
  const body = clean(source.body, 500);
  const tag = typeof source.tag === "string" && TAG.test(source.tag) ? source.tag : "";
  const category = clean(source.category, 32);
  return {
    title,
    body,
    url: safeNotificationPath(source.url),
    tag,
    category,
    call: parseCall(source.call),
  };
}
