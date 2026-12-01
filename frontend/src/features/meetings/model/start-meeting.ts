import { roomApi } from "../api/room-api";

/** Путь комнаты в кабинете по её приглашению: `https://…/meet/{token}` → `/app/meet/{token}`. */
export const roomPathOf = (link: string, base = "/app/meet") =>
  `${base}/${new URL(link, window.location.origin).pathname.split("/").at(-1) ?? ""}`;

/** A room link keeps the panel it opens from: the canonical `/meet/…` becomes `/store/meet/…` in the store. */
export function roomHrefOf(joinUrl: string, store: boolean): string {
  const base = store ? "/store/meet" : "/app/meet";
  if (joinUrl.startsWith("/meet/")) return roomPathOf(joinUrl, base);
  if (store && joinUrl.startsWith("/app/meet/")) return `${base}/${joinUrl.slice("/app/meet/".length)}`;
  return joinUrl;
}

/** «Начать сейчас»: новая комната в Личном пространстве; повтор нажатия с тем же ключом — та же комната. */
export async function startMeeting(idempotencyKey: string, base = "/app/meet"): Promise<string> {
  const room = await roomApi.open(idempotencyKey);
  return roomPathOf(room.link, base);
}
