import { type LoaderFunctionArgs, redirect } from "react-router";

import { ADMIN_HOME } from "@/features/admin-sign-in/domain/login-path";
import { adminSignedIn } from "@/features/admin-sign-in/model/admin-guard";
import { loginPathFor } from "@/features/identity/domain/next-path";
import { type PortalRole, ROLE_HOME } from "@/features/identity/domain/portal-role";
import type { Me } from "@/features/identity/domain/session";
import { closedPortalPath } from "@/features/identity/model/portal-access-store";
import { loadPortalAccess } from "@/features/identity/model/portal-session";
import { startSession } from "@/features/identity/model/session";
import { loadAppearance } from "@/features/preferences/model/appearance-actions";
import type { ModuleKey, ModulePanel } from "@/features/settings/domain/modules";
import { isModuleEnabled } from "@/features/settings/model/modules-store";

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
    // Внешний вид читается вместе с доступом: страница не рисуется, пока не известен режим стримера.
    const [access] = await Promise.all([loadPortalAccess(), loadAppearance()]);
    if (access === null) throw redirect(closedPortalPath());
    if (!access.roles.includes(role)) throw redirect(ROLE_HOME[access.roles[0] ?? "supplier"]);
    return null;
  };
}

/** Панель /app: только поставщик (или человек с этой ролью среди нескольких). */
export const supplierGuard = guardedBy("supplier");

/** Панель /store: только магазин. */
export const storeGuard = guardedBy("store");

/**
 * A switched-off tool has no page: its routes send the person to the panel's home. The loader runs on every
 * visit, so turning a tool off in Settings closes it without a reload.
 */
export function moduleGuard(panel: ModulePanel, module: ModuleKey, home: string) {
  return (): null => {
    if (!isModuleEnabled(panel, module)) throw redirect(home);
    return null;
  };
}

/** Общая проверка входа для страниц, которым роль не важна (подключение приложения). */
export async function signedInGuard({ request }: LoaderFunctionArgs): Promise<null> {
  await signedInPerson(request);
  await loadAppearance();
  return null;
}

/**
 * Админ-панель /admin: роль администратора в единой сессии, а до её появления — прежняя отдельная сессия
 * администратора (ADR 0049). Чужой роли — её собственный интерфейс, гостю — страница входа.
 */
export async function adminGuard({ request }: LoaderFunctionArgs): Promise<null> {
  const me = await startSession();
  if (me !== null) {
    const [access] = await Promise.all([loadPortalAccess(), loadAppearance()]);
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
