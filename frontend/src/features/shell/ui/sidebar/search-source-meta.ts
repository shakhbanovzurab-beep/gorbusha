import {
  Boxes,
  Calendar,
  Cpu,
  Factory,
  Flag,
  FolderOpen,
  Kanban,
  LayoutDashboard,
  LifeBuoy,
  type LucideIcon,
  Mail,
  MessageSquare,
  NotebookText,
  Package,
  Shapes,
  ShoppingCart,
  Store,
  Tags,
  TrendingUp,
  Users,
  Video,
} from "lucide-react";

import type { ModuleKey } from "@/features/settings/domain/modules";

import type { GlobalSourceId } from "../../model/search/types";
import type { ShellT } from "../navigation";

/** Search sources that belong to a switchable work tool; the rest are always available. */
export const SOURCE_MODULE: Partial<Record<string, ModuleKey>> = {
  notes: "meetings",
  tasks: "kanban",
  files: "files",
  mail: "mail",
  calendar: "calendar",
  meetings: "meetings",
  whiteboards: "whiteboards",
};

export const SOURCE_ICONS: Record<GlobalSourceId, LucideIcon> = {
  notes: NotebookText,
  tasks: Kanban,
  files: FolderOpen,
  mail: Mail,
  calendar: Calendar,
  messages: MessageSquare,
  meetings: Video,
  products: Boxes,
  inventory: Package,
  orders: ShoppingCart,
  sales: TrendingUp,
  suppliers: Factory,
  stores: Store,
  whiteboards: Shapes,
  support: LifeBuoy,
  users: Users,
  complaints: Flag,
  plans: Tags,
  models: Cpu,
  dashboard: LayoutDashboard,
  livekit: Video,
};

type Panel = "dashboard" | "store" | "admin";

/** The group's name in the panel's language; store and admin are Russian-only by design. */
export function sourceLabel(source: GlobalSourceId, panel: Panel, t: ShellT): string {
  switch (source) {
    case "notes":
      return t("nav.notes");
    case "tasks":
      return t("nav.kanban");
    case "files":
      return t("nav.fileManager");
    case "mail":
      return t("nav.mail");
    case "calendar":
      return t("nav.calendar");
    case "messages":
      return t("nav.messages");
    case "meetings":
      return t("nav.meetings");
    case "products":
      return panel === "store" ? "Каталог" : t("nav.products");
    case "inventory":
      return "Мои товары";
    case "orders":
      return panel === "store" ? "Закупки" : t("nav.orders");
    case "sales":
      return "Продажи";
    case "suppliers":
      return "Поставщики";
    case "stores":
      return t("nav.stores");
    case "whiteboards":
      return t("nav.whiteboards");
    case "support":
      return panel === "admin" ? "Поддержка" : t("userMenu.support");
    case "users":
      return "Пользователи";
    case "complaints":
      return "Жалобы";
    case "plans":
      return "Тарифы и промокоды";
    case "models":
      return "AI-модели";
    case "dashboard":
      return "Дашборд";
    case "livekit":
      return "LiveKit";
  }
}
