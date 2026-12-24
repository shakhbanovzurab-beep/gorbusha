import { type LoaderFunctionArgs, type RouteObject, redirect } from "react-router";

// Маршрут-редирект ничего не отрисовывает: loader уводит со страницы до отрисовки.
const NoContent = () => null;

/** Цель с добавленными параметрами запроса исходного адреса, как всегда делали редиректы кабинета. */
export function redirectTarget(requestUrl: string, target: string): string {
  const source = new URL(requestUrl);
  const destination = new URL(target, source.origin);
  for (const [key, value] of source.searchParams)
    if (!destination.searchParams.has(key)) destination.searchParams.append(key, value);
  return `${destination.pathname}${destination.search}`;
}

/** Маршрут, уводящий со своего адреса. Слайс, чей экран переехал, добавляет сюда старый адрес. */
export function redirectRoute(path: string, target: string): RouteObject {
  return {
    path,
    loader: ({ request }: LoaderFunctionArgs) => redirect(redirectTarget(request.url, target)),
    Component: NoContent,
  };
}

/**
 * Короткие ссылки, которые люди пересылают друг другу: встреча и трансляция. Граница ведёт их на страницу кабинета
 * сама, но переход внутри кабинета и прежний service worker до неё не доходят — тогда ведёт этот маршрут.
 */
const inviteRoute = (path: string, page: string): RouteObject => ({
  path: `${path}/:token`,
  loader: ({ params }: LoaderFunctionArgs) => redirect(`${page}/${encodeURIComponent(params.token ?? "")}`),
  Component: NoContent,
});

export const inviteRoutes: RouteObject[] = [
  inviteRoute("/meet", "/app/meet"),
  inviteRoute("/j", "/app/meet"),
  inviteRoute("/rooms/join", "/app/meet"),
  inviteRoute("/live", "/app/live"),
];

/** Старые адреса кабинета внутри /app и /admin: экраны, ставшие вкладками. */
export const legacyRedirects: RouteObject[] = [
  redirectRoute("/admin/analytics", "/admin/dashboard"),
  redirectRoute("/admin/crm", "/admin/dashboard"),
  redirectRoute("/admin/crm-v1", "/admin/dashboard"),
];
