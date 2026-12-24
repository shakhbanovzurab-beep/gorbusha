import { type RouteObject, redirect } from "react-router";

import { adminLoginPathOf } from "@/features/admin-sign-in/domain/login-path";

import { adminPanelRoutes } from "./admin-panel";
import { adminSignInGuard, signedInGuard } from "./guards";
import { page, pageWithData } from "./lazy-page";
import { inviteRoutes, redirectRoute } from "./redirects";

// Экраны админки (`/admin/<экран>`): адрес входа не может занять ни один из них.
const ADMIN_SCREENS = adminPanelRoutes.flatMap((route) => route.children ?? []).flatMap((child) => child.path ?? []);
const ADMIN_LOGIN_PATH = adminLoginPathOf(import.meta.env.VITE_ADMIN_LOGIN_PATH, ADMIN_SCREENS);

/** Страницы кабинета вне обеих панелей; граница отдаёт их из кабинета (ADR 0021 §3, F2-D5). */
export const standaloneRoutes: RouteObject[] = [
  // The site root is the front door: a full page request is redirected by the edge, a client-side
  // click lands here and goes to the same entry point.
  { index: true, loader: () => redirect("/app/login") },
  {
    // Общий каркас входа (своим чанком): афиша не перезапускается при переходе между этими страницами.
    ...page(() => import("../layouts/auth")),
    children: [
      {
        path: "/app/login",
        ...pageWithData(
          () => import("../pages/standalone/login-loader"),
          () => import("../pages/standalone/login"),
        ),
      },
      {
        path: "/app/connect",
        loader: signedInGuard,
        ...page(() => import("../pages/standalone/connect")),
      },
    ],
  },
  { path: "/oauth/callback", ...page(() => import("../pages/standalone/oauth-callback")) },
  // Комната встречи: войти может и гость по ссылке, поэтому вне охраны панели (meetings A9).
  { path: "/app/meet/:token", ...page(() => import("../pages/standalone/meet")) },
  { path: "/store/meet/:token", ...page(() => import("../pages/standalone/meet")) },
  ...inviteRoutes,
  // Трансляция: зритель входит по ссылке и гостем (meetings A12a).
  { path: "/app/live/:token", ...page(() => import("../pages/standalone/live")) },
  // Публичная ссылка на файл: пароль, если он задан, проверяется на странице (файлы FL-D9).
  { path: "/app/share/:token", ...page(() => import("../pages/standalone/share")) },
  // Истёкшая или неизвестная ссылка на накладную: сервер ведёт сюда вместо PDF (ADR 0111).
  { path: "/app/invoice-unavailable", ...page(() => import("../pages/standalone/invoice-unavailable")) },
  { path: "/unauthorized", ...page(() => import("../pages/standalone/unauthorized")) },
  // Вход в админку — по адресу из сборки (ADR 0049); без него маршрута нет.
  ...(ADMIN_LOGIN_PATH
    ? [
        {
          path: ADMIN_LOGIN_PATH,
          loader: adminSignInGuard,
          ...page(() => import("../pages/admin/sign-in")),
        },
      ]
    : []),
  // Прежние адреса регистрации и восстановления пароля больше не имеют экранов.
  redirectRoute("/app/register", "/app/login"),
  redirectRoute("/app/start", "/app/login"),
  redirectRoute("/app/login/forgot", "/app/login"),
  redirectRoute("/app/login/reset", "/app/login"),
  redirectRoute("/app/reset", "/app/login"),
  redirectRoute("/app/forgot", "/app/login"),
];
