import { ApiError } from "@/lib/api/errors";

import {
  demoResetToken,
  type PortalAccess,
  readPortalAccess,
  requestPasswordReset,
  signInWithPassword,
} from "../api/portal-api";
import { type PortalRole, portalHomeOf } from "../domain/portal-role";
import { attempt, type Outcome } from "./outcome";
import { portalAccess, setPortalAccess } from "./portal-access-store";
import { accessToken, signedIn, startSession } from "./session";

/**
 * Пока сервер не умеет роли экосистемы (в репозитории это отдельный маршрут), вошедший человек сохраняет
 * доступ к обоим торговым интерфейсам: так старые установки не ломаются, а охрана ролей включается сразу,
 * как только маршрут появляется. Админка в этом случае остаётся на своей прежней сессии.
 */
const LEGACY_ACCESS: PortalAccess = { role: "supplier", roles: ["supplier", "store"], home: "/app/dashboard" };

/** Роль текущей сессии; null — человек не вошёл. Сбой самого маршрута ролей не выкидывает из кабинета. */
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
    setPortalAccess(LEGACY_ACCESS);
    return LEGACY_ACCESS;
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
export function signInPortal(email: string, password: string, next: string | null): Promise<Outcome<string>> {
  return attempt(async () => {
    const tokens = await signInWithPassword(email.trim(), password);
    await signedIn(tokens.access_token);
    const access = await loadPortalAccess(true);
    return access === null ? "/app/register" : portalHomeOf(access.roles, next);
  });
}

/** Письмо со ссылкой на новый пароль; ответ не говорит, есть ли аккаунт. */
export function requestPortalReset(email: string): Promise<Outcome<void>> {
  return attempt(() => requestPasswordReset(email.trim()));
}

/** Только для разработки: ссылка, которую показало бы письмо, или null. */
export async function demoResetFor(email: string): Promise<string | null> {
  try {
    return (await demoResetToken(email.trim())).token;
  } catch {
    return null;
  }
}
