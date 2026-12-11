import { type LoaderFunctionArgs, redirect } from "react-router";

import { portalHomeOf } from "@/features/identity/domain/portal-role";
import { loadPortalAccess } from "@/features/identity/model/portal-session";
import { startSession } from "@/features/identity/model/session";

export type LoginEntry = { next?: string };

/**
 * Единая страница входа по почте и паролю, которые выдал администратор (ADR 0095). Вошедшего человека сразу
 * ведёт в интерфейс его роли; `next` учитывается, только если роль его открывает.
 */
export async function loader({ request }: LoaderFunctionArgs): Promise<LoginEntry> {
  const next = new URL(request.url).searchParams.get("next") || null;
  const me = await startSession();
  if (me !== null) {
    const access = await loadPortalAccess(true);
    throw redirect(access === null ? "/unauthorized" : portalHomeOf(access.roles, next));
  }
  return next === null ? {} : { next };
}
