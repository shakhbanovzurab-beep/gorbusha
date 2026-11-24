import {
  Boxes,
  Calendar,
  Factory,
  FolderOpen,
  Kanban,
  LayoutDashboard,
  Mail,
  MessageSquare,
  PenTool,
  ShoppingCart,
  TrendingUp,
  Video,
} from "lucide-react";

import type { NavGroup } from "./navigation";

/**
 * The shop platform's sidebar. It mirrors the supplier cabinet section by section, but the counterpart of
 * «Магазины» is the supplier directory and «Товары» is the whole market. The store platform is Russian-only,
 * so its labels live here, like the admin panel's.
 */
export const storePanelItems: NavGroup[] = [
  {
    id: 1,
    label: "Аналитика",
    items: [{ id: "store-dashboard", title: "Дашборд", url: "/store/dashboard", icon: LayoutDashboard }],
  },
  {
    id: 2,
    label: "Основное меню",
    items: [
      { id: "store-suppliers", title: "Поставщики", url: "/store/suppliers", icon: Factory },
      { id: "store-products", title: "Товары", url: "/store/products", icon: Boxes },
      { id: "store-orders", title: "Заказы", url: "/store/orders", icon: ShoppingCart },
      { id: "store-sales", title: "Продажи", url: "/store/sales", icon: TrendingUp },
      { id: "store-messages", title: "Сообщения", url: "/store/messages", icon: MessageSquare },
      { id: "store-mail", title: "Почта", url: "/store/inbox", icon: Mail },
    ],
  },
  {
    id: 3,
    label: "Коммуникации и планирование",
    items: [
      { id: "store-meetings", title: "Встречи", url: "/store/meetings", icon: Video },
      { id: "store-calendar", title: "Календарь", url: "/store/calendar", icon: Calendar },
    ],
  },
  {
    id: 4,
    label: "Рабочие инструменты",
    items: [
      { id: "store-kanban", title: "Канбан", url: "/store/kanban", icon: Kanban },
      { id: "store-whiteboards", title: "Доски", url: "/store/whiteboards", icon: PenTool },
      { id: "store-files", title: "Файлы", url: "/store/file-manager", icon: FolderOpen },
    ],
  },
];
