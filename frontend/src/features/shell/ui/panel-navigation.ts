import { useTranslations } from "use-intl";

import { useModules } from "@/features/settings/model/modules-store";
import type { Panel } from "@/lib/panel";

import { panelHomeUrls } from "../domain/panel";
import { type NavigationCounts, useNavigationCounts } from "../model/navigation-counts";
import { useNotificationSound } from "../model/use-notification-sound";
import { adminSidebarItems } from "./admin-navigation";
import { type NavGroup, type NavMainLinkItem, userPanelItems, withEnabledModules } from "./navigation";
import { storePanelItems } from "./store-navigation";

/** Разделы, которые телефон держит под большим пальцем; остальные открывает «Меню» рядом с ними. */
const PHONE_TABS: Record<Panel, ReadonlySet<string>> = {
  dashboard: new Set(["dashboard", "products", "orders", "messages"]),
  store: new Set(["store-dashboard", "store-products", "store-orders", "store-messages"]),
  admin: new Set(["admin-dashboard", "users", "support", "complaints"]),
};

function withCounts(items: NavGroup[], counts: NavigationCounts): NavGroup[] {
  return items.map((group) => ({
    ...group,
    items: group.items.map((item) => {
      const count = counts[item.id] ?? 0;
      return count > 0 ? { ...item, count } : item;
    }),
  }));
}

/** Navigation of one panel with its live counters: the sidebar, the phone tab bar and the header title share it. */
export function usePanelNavigation(panel: Panel): NavGroup[] {
  const t = useTranslations("shell");
  const modules = useModules(panel === "store" ? "store" : "dashboard");
  const { counts, ready } = useNavigationCounts(panel);
  useNotificationSound(counts, panel, ready);
  if (panel === "admin") return withCounts(adminSidebarItems, counts);
  return withCounts(withEnabledModules(panel === "store" ? storePanelItems : userPanelItems(t), modules), counts);
}

const linksOf = (groups: readonly NavGroup[]) =>
  groups.flatMap((group) => group.items).filter((item): item is NavMainLinkItem => item.subItems === undefined);

/** Открыт ли раздел: сам его адрес или страница под ним. Домашний раздел активен только на себе. */
export const isLinkActive = (item: NavMainLinkItem, pathname: string, panel: Panel) =>
  pathname === item.url || (item.url !== panelHomeUrls[panel] && pathname.startsWith(`${item.url}/`));

export const phoneTabs = (groups: readonly NavGroup[], panel: Panel): NavMainLinkItem[] =>
  linksOf(groups).filter((item) => PHONE_TABS[panel].has(item.id));

/** Раздел, которому принадлежит открытая страница; undefined — страница вне меню. */
export const activeLink = (groups: readonly NavGroup[], pathname: string, panel: Panel): NavMainLinkItem | undefined =>
  linksOf(groups).find((item) => isLinkActive(item, pathname, panel));
