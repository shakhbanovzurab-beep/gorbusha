import type { RouteObject } from "react-router";

import { page } from "./lazy-page";
import { redirectRoute } from "./redirects";

/** Админ-панель /admin/*, только на русском. */
export const adminPanelRoutes: RouteObject[] = [
  {
    path: "/admin",
    ...page(() => import("../layouts/admin-panel")),
    children: [
      redirectRoute("", "/admin/dashboard"),
      { path: "dashboard", ...page(() => import("../pages/admin/dashboard")) },
      { path: "ai-models", ...page(() => import("../pages/admin/ai-models")) },
      { path: "plans", ...page(() => import("../pages/admin/plans")) },
      { path: "livekit", ...page(() => import("../pages/admin/livekit")) },
      { path: "support", ...page(() => import("../pages/admin/support")) },
      { path: "complaints", ...page(() => import("../pages/admin/complaints")) },
      { path: "users", ...page(() => import("../pages/admin/users")) },
      { path: "users/:id", ...page(() => import("../pages/admin/user")) },
    ],
  },
];
