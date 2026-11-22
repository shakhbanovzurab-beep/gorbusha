import type { PortalAccess } from "../api/portal-api";

/** Роль сессии в памяти вкладки: её читают охрана маршрутов и страница входа, не повторяя запрос. */
let value: PortalAccess | null = null;

export function portalAccess(): PortalAccess | null {
  return value;
}

export function setPortalAccess(access: PortalAccess | null): void {
  value = access;
}
