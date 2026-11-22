import { type LoaderFunctionArgs, redirect } from "react-router";

import { ADMIN_HOME } from "@/features/admin-sign-in/domain/login-path";
import { adminSignedIn } from "@/features/admin-sign-in/model/admin-guard";
import { loginPathFor } from "@/features/identity/domain/next-path";
import { ROLE_HOME, type PortalRole } from "@/features/identity/domain/portal-role";
import type { Me } from "@/features/identity/domain/session";
import { loadPortalAccess } from "@/features/identity/model/portal-session";
import { startSession } from "@/features/identity/model/session";

function pageOf(request: Request): string {
  const url = new URL(request.url);
  return `${url.pathname}${url.search}`;
}

async function signedInPerson(request: Request): Promise<Me> {
  const me = await startSession();
  if (me === null) throw redirect(loginPathFor(pageOf(request)));
  return me;
}

/**
 * Охрана интерфейса: человек вошёл и его роль открывает именно этот интерфейс. Роль другой стороны уводит
 * в её собственный кабинет, а не показывает чужой экран или «не найдено».
 */
function guardedBy(role: PortalRole) {
  return async ({ request }: LoaderFunctionArgs): Promise<null> => {
    await signedInPerson(request);
    const access = await loadPortalAccess();
    if (access === null) throw redirect("/unauthorized");
    if (!access.roles.includes(role)) throw redirect(ROLE_HOME[access.roles[0] ?? "supplier"]);
    return null;
  };
}

/** Панель /app: только поставщик (или человек с этой ролью среди нескольких). */
export const supplierGuard = guardedBy("supplier");

/** Панель /store: только магазин. */
export const storeGuard = guardedBy("store");

/** Общая проверка входа для страниц, которым роль не важна (подключение приложения). */
export async function signedInGuard({ request }: LoaderFunctionArgs): Promise<null> {
  await signedInPerson(request);
  return null;
}

/**
 * Админ-панель /admin: роль администратора в единой сессии, а до её появления — прежняя отдельная сессия
 * администратора (ADR 0049). Чужой роли — её собственный интерфейс, гостю — страница входа.
 */
export async function adminGuard({ request }: LoaderFunctionArgs): Promise<null> {
  const me = await startSession();
  if (me !== null) {
    const access = await loadPortalAccess();
    if (access?.roles.includes("admin")) return null;
    if (access !== null) throw redirect(ROLE_HOME[access.roles[0] ?? "supplier"]);
  }
  if (await adminSignedIn()) return null;
  throw redirect(loginPathFor(pageOf(request)));
}

/** Страница входа в админку: вошедшего администратора сразу ведёт в админку. */
export async function adminSignInGuard(): Promise<null> {
  if (await adminSignedIn()) throw redirect(ADMIN_HOME);
  return null;
}
