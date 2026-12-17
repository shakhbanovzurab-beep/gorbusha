import { ApiError } from "@/lib/api/errors";

import { type PortalAccess, readPortalAccess, signInWithPassword } from "../api/portal-api";
import { type PortalRole, portalHomeOf } from "../domain/portal-role";
import { attempt, type Outcome } from "./outcome";
import { portalAccess, setPortalAccess } from "./portal-access-store";
import { accessToken, signedIn, startSession } from "./session";

/**
 * Роль текущей сессии; null — человек не вошёл. Отказ аутентификации — выход, а сбой маршрута ролей
 * пробрасывается: охрана закрывается, а не открывает оба кабинета по догадке.
 */
export async function loadPortalAccess(force = false): Promise<PortalAccess | null> {
  const current = portalAccess();
  if (current !== null && !force) return current;
  const token = accessToken();
  if (token === null) {
    setPortalAccess(null);
    return null;
  }
  try {
    const access = await readPortalAccess(token);
    setPortalAccess(access);
    return access;
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
      setPortalAccess(null);
      return null;
    }
    throw error;
  }
}

/** Вошедший человек с ролью; null — сессии нет. */
export async function enterPortal(): Promise<PortalAccess | null> {
  const me = await startSession();
  if (me === null) {
    setPortalAccess(null);
    return null;
  }
  return loadPortalAccess(true);
}

/** Открывает ли текущая роль адрес интерфейса. */
export function roleOpens(access: PortalAccess, role: PortalRole): boolean {
  return access.roles.includes(role);
}

/**
 * Вход: сервер проверяет пароль и ставит сессию, кабинет спрашивает роль и возвращает адрес, куда идти.
 * `next` учитывается, только если его открывает одна из ролей человека.
 */
export function signInPortal(
  email: string,
  password: string,
  next: string | null,
  captchaToken: string | null,
): Promise<Outcome<string>> {
  return attempt(async () => {
    const tokens = await signInWithPassword(email.trim(), password, captchaToken);
    await signedIn(tokens.access_token);
    const access = await loadPortalAccess(true);
    return access === null ? "/unauthorized" : portalHomeOf(access.roles, next);
  });
}
