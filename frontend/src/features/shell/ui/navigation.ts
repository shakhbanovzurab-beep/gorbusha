import {
  Boxes,
  Calendar,
  FolderOpen,
  Kanban,
  LayoutDashboard,
  type LucideIcon,
  Mail,
  MessageSquare,
  Shapes,
  Store,
  TrendingUp,
  Video,
} from "lucide-react";
import type { useTranslations } from "use-intl";

import { MODULE_NAV_IDS, type ModuleKey, type ModuleToggles } from "@/features/settings/domain/modules";

/** The shell's translator, for building labelled navigation outside a component. */
export type ShellT = ReturnType<typeof useTranslations<"shell">>;

export type NavBadge = "new" | "soon";

export interface NavSubItem {
  id: string;
  title: string;
  url: string;
  icon?: LucideIcon;
  badge?: NavBadge;
  disabled?: boolean;
  newTab?: boolean;
}

interface NavItemBase {
  id: string;
  title: string;
  icon?: LucideIcon;
  badge?: NavBadge;
  /** Live queue size; zero hides the counter. */
  count?: number;
  disabled?: boolean;
  newTab?: boolean;
}

export interface NavMainLinkItem extends NavItemBase {
  url: string;
  subItems?: never;
}

export interface NavMainParentItem extends NavItemBase {
  subItems: NavSubItem[];
}

export type NavMainItem = NavMainLinkItem | NavMainParentItem;

export interface NavGroup {
  id: number;
  label?: string;
  items: NavMainItem[];
}

/** The section a sidebar link opens: the last segment of its URL. */
export const sectionOf = (url: string): string => url.split("/").filter(Boolean).at(-1) ?? "";

/** The module a sidebar link belongs to. */
function moduleOf(url: string): ModuleKey | null {
  const segment = sectionOf(url);
  const found = (Object.keys(MODULE_NAV_IDS) as ModuleKey[]).find((key) => MODULE_NAV_IDS[key] === segment);
  return found ?? null;
}

/** Whether a link belongs to a tool that is still on. */
export function navUrlEnabled(url: string, modules: ModuleToggles): boolean {
  const key = moduleOf(url);
  return key === null || modules[key];
}

/** Drop the links of switched-off tools; a group left empty disappears with them. */
export function withEnabledModules(groups: NavGroup[], modules: ModuleToggles): NavGroup[] {
  return groups
    .map((group) => ({
      ...group,
      items: group.items.filter((item) => ("url" in item ? navUrlEnabled(item.url, modules) : true)),
    }))
    .filter((group) => group.items.length > 0);
}

/** The user panel's sidebar, worded in the interface language, in four labelled groups. */
export function userPanelItems(t: ShellT): NavGroup[] {
  return [
    {
      id: 1,
      label: t("nav.analytics"),
      items: [{ id: "dashboard", title: t("nav.dashboard"), url: "/app/dashboard", icon: LayoutDashboard }],
    },
    {
      id: 2,
      label: t("nav.mainGroup"),
      items: [
        { id: "products", title: t("nav.products"), url: "/app/products", icon: Boxes },
        { id: "stores", title: t("nav.stores"), url: "/app/stores", icon: Store },
        { id: "orders", title: t("nav.orders"), url: "/app/orders", icon: TrendingUp },
        { id: "messages", title: t("nav.messages"), url: "/app/messages", icon: MessageSquare },
      ],
    },
    {
      id: 3,
      label: t("nav.communicationsGroup"),
      items: [
        { id: "meetings", title: t("nav.meetings"), url: "/app/meetings", icon: Video },
        { id: "mail", title: t("nav.mail"), url: "/app/mail", icon: Mail },
        { id: "calendar", title: t("nav.calendar"), url: "/app/calendar", icon: Calendar },
      ],
    },
    {
      id: 4,
      label: t("nav.toolsGroup"),
      items: [
        { id: "kanban", title: t("nav.kanban"), url: "/app/kanban", icon: Kanban },
        { id: "whiteboards", title: t("nav.whiteboards"), url: "/app/whiteboards", icon: Shapes },
        { id: "file-manager", title: t("nav.fileManager"), url: "/app/file-manager", icon: FolderOpen },
      ],
    },
  ];
}
