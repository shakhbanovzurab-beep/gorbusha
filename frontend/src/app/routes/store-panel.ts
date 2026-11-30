import type { RouteObject } from "react-router";

import { page, pageWithData } from "./lazy-page";
import { redirectRoute } from "./redirects";

/** Панель магазина /store/*: независимая навигация и общая рамка панели. */
export const storePanelRoutes: RouteObject[] = [
  {
    path: "/store/inbox",
    ...page(() => import("../layouts/inbox")),
    children: [{ index: true, ...page(() => import("../pages/store/inbox")) }],
  },
  {
    path: "/store",
    ...page(() => import("../layouts/store-panel")),
    children: [
      redirectRoute("", "/store/dashboard"),
      { path: "dashboard", ...page(() => import("../pages/store/dashboard")) },
      { path: "suppliers", ...page(() => import("../pages/store/suppliers")) },
      { path: "products", ...page(() => import("../pages/store/products")) },
      { path: "orders", ...page(() => import("../pages/store/orders")) },
      { path: "my-products", ...page(() => import("../pages/store/my-products")) },
      { path: "sales", ...page(() => import("../pages/store/sales")) },
      { path: "messages", ...page(() => import("../pages/store/messages")) },
      { path: "mail", ...page(() => import("../pages/store/mail")) },
      { path: "upgrade", ...page(() => import("../pages/store/upgrade")) },
      { path: "support", ...page(() => import("../pages/store/support")) },
      { path: "meetings", ...page(() => import("../pages/store/meetings")) },
      {
        path: "meetings/notes/:id",
        ...pageWithData(
          () => import("../pages/user/note-loader"),
          () => import("../pages/user/note"),
        ),
      },
      redirectRoute("notes", "/store/meetings?view=notes"),
      {
        path: "notes/:id",
        ...pageWithData(
          () => import("../pages/user/note-loader"),
          () => import("../pages/user/note"),
        ),
      },
      { path: "calendar", ...page(() => import("../pages/store/calendar")) },
      { path: "kanban", ...page(() => import("../pages/store/kanban")) },
      { path: "whiteboards", ...page(() => import("../pages/store/whiteboards")) },
      { path: "whiteboards/:id", ...page(() => import("../pages/store/whiteboard")) },
      {
        path: "file-manager",
        ...page(() => import("../layouts/store-file-manager")),
        children: [
          { index: true, ...page(() => import("../pages/store/file-manager")) },
          { path: "folders/:folderId", ...page(() => import("../pages/store/folder")) },
        ],
      },
    ],
  },
];
