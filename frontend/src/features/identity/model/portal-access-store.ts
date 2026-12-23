import type { PortalAccess } from "../api/portal-api";

/** Роль сессии в памяти вкладки: её читают охрана маршрутов и страница входа, не повторяя запрос. */
let value: PortalAccess | null = null;
/** Код, с которым сервер отказал в роли; null — отказа не было или сервер причины не назвал. */
let refusedWith: string | null = null;

export function portalAccess(): PortalAccess | null {
  return value;
}

export function setPortalAccess(access: PortalAccess | null, refusal: string | null = null): void {
  value = access;
  refusedWith = refusal;
}

/** Страница для вошедшего человека без кабинета; причину несёт адрес, поэтому она переживает перезагрузку. */
export function closedPortalPath(): string {
  return refusedWith === "account_awaiting_payment" ? "/unauthorized?reason=payment" : "/unauthorized";
}
