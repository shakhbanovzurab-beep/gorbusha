import { Cpu, LayoutDashboard, LifeBuoy, Users, Video, Wallet } from "lucide-react";

import type { NavGroup } from "./navigation";

/** The admin panel's sidebar. The admin panel is written in Russian only, so its labels live here, not in the catalogs. */
export const adminSidebarItems: NavGroup[] = [
  {
    id: 1,
    items: [{ id: "admin-dashboard", title: "Дашборд", url: "/admin/dashboard", icon: LayoutDashboard }],
  },
  {
    id: 2,
    label: "Пользователи и доступ",
    items: [{ id: "users", title: "Пользователи", url: "/admin/users", icon: Users }],
  },
  {
    id: 3,
    label: "Монетизация",
    items: [{ id: "billing", title: "Финансы и биллинг", url: "/admin/billing", icon: Wallet }],
  },
  {
    id: 4,
    label: "Платформа",
    items: [
      { id: "ai-models", title: "AI-модели", url: "/admin/ai-models", icon: Cpu },
      { id: "livekit", title: "LiveKit", url: "/admin/livekit", icon: Video },
    ],
  },
  {
    id: 5,
    label: "Сопровождение",
    items: [{ id: "support", title: "Поддержка", url: "/admin/support", icon: LifeBuoy }],
  },
];
