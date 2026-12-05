import type { RouteObject } from "react-router";

import { moduleGuard } from "./guards";
import { page, pageWithData } from "./lazy-page";
import { redirectRoute } from "./redirects";

const meetings = moduleGuard("dashboard", "meetings", "/app/dashboard");
const mail = moduleGuard("dashboard", "mail", "/app/dashboard");
const calendar = moduleGuard("dashboard", "calendar", "/app/dashboard");
const kanban = moduleGuard("dashboard", "kanban", "/app/dashboard");
const whiteboards = moduleGuard("dashboard", "whiteboards", "/app/dashboard");
const files = moduleGuard("dashboard", "files", "/app/dashboard");

/** Пользовательская панель /app/*: отдельная почта, затем все страницы в рамке панели. */
export const userPanelRoutes: RouteObject[] = [
  {
    path: "/app/inbox",
    loader: mail,
    ...page(() => import("../layouts/inbox")),
    children: [{ index: true, ...page(() => import("../pages/user/inbox")) }],
  },
  {
    path: "/app/schema",
    ...page(() => import("../pages/user/schema")),
  },
  {
    path: "/app",
    ...page(() => import("../layouts/user-panel")),
    children: [
      redirectRoute("", "/app/dashboard"),
      { path: "dashboard", ...page(() => import("../pages/user/dashboard")) },
      { path: "calendar", loader: calendar, ...page(() => import("../pages/user/calendar")) },
      {
        path: "file-manager",
        loader: files,
        ...page(() => import("../layouts/file-manager")),
        children: [
          { index: true, ...page(() => import("../pages/user/file-manager")) },
          { path: "folders/:folderId", ...page(() => import("../pages/user/folder")) },
        ],
      },
      { path: "kanban", loader: kanban, ...page(() => import("../pages/user/kanban")) },
      { path: "whiteboards", loader: whiteboards, ...page(() => import("../pages/user/whiteboards")) },
      { path: "whiteboards/:id", loader: whiteboards, ...page(() => import("../pages/user/whiteboard")) },
      { path: "meetings", loader: meetings, ...page(() => import("../pages/user/meetings")) },
      {
        path: "meetings/notes/:id",
        loader: meetings,
        ...pageWithData(
          () => import("../pages/user/note-loader"),
          () => import("../pages/user/note"),
        ),
      },
      redirectRoute("notes", "/app/meetings?view=notes"),
      {
        path: "notes/:id",
        loader: meetings,
        ...pageWithData(
          () => import("../pages/user/note-loader"),
          () => import("../pages/user/note"),
        ),
      },
      { path: "messages", ...page(() => import("../pages/user/messages")) },
      { path: "mail", loader: mail, ...page(() => import("../pages/user/mail")) },
      { path: "orders", ...page(() => import("../pages/user/orders")) },
      { path: "stores", ...page(() => import("../pages/user/stores")) },
      { path: "products", ...page(() => import("../pages/user/products")) },
      { path: "support", ...page(() => import("../pages/user/support")) },
      { path: "upgrade", ...page(() => import("../pages/user/upgrade")) },
    ],
  },
];
