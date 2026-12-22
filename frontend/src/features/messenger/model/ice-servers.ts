import { type IceServers, readIceServers } from "../api/calls-api";

let granted: { servers: RTCIceServer[]; until: number } | null = null;
let asking: Promise<RTCIceServer[]> | null = null;

/** Доступ берётся с запасом: он должен дожить до перезапуска связи посреди разговора. */
const USABLE_SHARE = 0.5;

function keep(answer: IceServers): RTCIceServer[] {
  const servers = answer.ice_servers.map(({ urls, username, credential }) => ({
    urls,
    ...(username && credential ? { username, credential } : {}),
  }));
  granted = { servers, until: Date.now() + answer.expires_in * 1_000 * USABLE_SHARE };
  return servers;
}

/**
 * STUN и TURN для звонка. Просим заранее — на входящем вызове и у открытой беседы, — чтобы соединение не ждало
 * ответа сервера. Сервер не ответил — пробуем прежний доступ или прямое соединение.
 */
export function iceServers(): Promise<RTCIceServer[]> {
  if (granted && Date.now() < granted.until) return Promise.resolve(granted.servers);
  asking ??= readIceServers()
    .then(keep)
    .catch(() => granted?.servers ?? [])
    .finally(() => {
      asking = null;
    });
  return asking;
}
