import type { RouteObject } from "react-router";

import { page, pageWithData } from "./lazy-page";
import { redirectRoute } from "./redirects";

/** Пользовательская панель /app/*: отдельная почта, затем все страницы в рамке панели. */
export const userPanelRoutes: RouteObject[] = [
  {
    path: "/app/inbox",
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
      { path: "calendar", ...page(() => import("../pages/user/calendar")) },
      {
        path: "file-manager",
        ...page(() => import("../layouts/file-manager")),
        children: [
          { index: true, ...page(() => import("../pages/user/file-manager")) },
          { path: "folders/:folderId", ...page(() => import("../pages/user/folder")) },
        ],
      },
      { path: "kanban", ...page(() => import("../pages/user/kanban")) },
      { path: "whiteboards", ...page(() => import("../pages/user/whiteboards")) },
      { path: "whiteboards/:id", ...page(() => import("../pages/user/whiteboard")) },
      { path: "meetings", ...page(() => import("../pages/user/meetings")) },
      {
        path: "meetings/notes/:id",
        ...pageWithData(
          () => import("../pages/user/note-loader"),
          () => import("../pages/user/note"),
        ),
      },
      redirectRoute("notes", "/app/meetings?view=notes"),
      {
        path: "notes/:id",
        ...pageWithData(
          () => import("../pages/user/note-loader"),
          () => import("../pages/user/note"),
        ),
      },
      { path: "messages", ...page(() => import("../pages/user/messages")) },
      { path: "mail", ...page(() => import("../pages/user/mail")) },
      { path: "orders", ...page(() => import("../pages/user/orders")) },
      { path: "stores", ...page(() => import("../pages/user/stores")) },
      { path: "products", ...page(() => import("../pages/user/products")) },
      { path: "support", ...page(() => import("../pages/user/support")) },
      { path: "upgrade", ...page(() => import("../pages/user/upgrade")) },
    ],
  },
];
