import { type LoaderFunctionArgs, redirect } from "react-router";

import { safeNext } from "@/features/identity/domain/next-path";
import { portalHomeOf } from "@/features/identity/domain/portal-role";
import { type SocialReturn, socialRefusalPath, socialReturnOf } from "@/features/identity/domain/social-return";
import { loadPortalAccess } from "@/features/identity/model/portal-session";
import { startSession } from "@/features/identity/model/session";
import { finishSocialSignIn } from "@/features/identity/model/social-sign-in";

export type LoginEntry = Exclude<SocialReturn, { kind: "session" }> & { next?: string };

/**
 * Единая страница входа. Вошедшего человека сразу ведёт в интерфейс его роли; `next` учитывается, только если
 * роль его открывает. Билет сервиса обменивается здесь же, один раз, как раньше.
 */
export async function loader({ request }: LoaderFunctionArgs): Promise<LoginEntry> {
  const params = new URL(request.url).searchParams;
  const next = params.get("next") || null;
  const entry = socialReturnOf(params);
  if (entry.kind === "session") {
    const outcome = await finishSocialSignIn(entry.ticket);
    if (outcome.kind === "refused") throw redirect(socialRefusalPath("/app/login", outcome.problem, safeNext(next)));
    const access = await loadPortalAccess(true);
    throw redirect(access === null ? "/app/register" : portalHomeOf(access.roles, next));
  }
  if (entry.kind === "consent") return entry;
  const me = await startSession();
  if (me !== null) {
    const access = await loadPortalAccess(true);
    throw redirect(access === null ? "/app/register" : portalHomeOf(access.roles, next));
  }
  return { ...entry, next: next ?? undefined };
}
