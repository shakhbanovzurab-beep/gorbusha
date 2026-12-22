import { useTranslations } from "use-intl";

import { tabsOf } from "@/features/preferences/domain/phone-tabs";
import { useAppearance } from "@/features/preferences/model/use-appearance";
import { useModules } from "@/features/settings/model/modules-store";
import type { Panel } from "@/lib/panel";

import { panelHomeUrls } from "../domain/panel";
import { type NavigationCounts, useNavigationCounts } from "../model/navigation-counts";
import { useNotificationSound } from "../model/use-notification-sound";
import { adminSidebarItems } from "./admin-navigation";
import { type NavGroup, type NavMainLinkItem, sectionOf, userPanelItems, withEnabledModules } from "./navigation";
import { storePanelItems } from "./store-navigation";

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

export const linksOf = (groups: readonly NavGroup[]) =>
  groups.flatMap((group) => group.items).filter((item): item is NavMainLinkItem => item.subItems === undefined);

/** Открыт ли раздел: сам его адрес или страница под ним. Домашний раздел активен только на себе. */
export const isLinkActive = (item: NavMainLinkItem, pathname: string, panel: Panel) =>
  pathname === item.url || (item.url !== panelHomeUrls[panel] && pathname.startsWith(`${item.url}/`));

/** Выбранные разделы в выбранном порядке; раздел выключенного инструмента ждёт, пока его включат. */
export const phoneTabs = (groups: readonly NavGroup[], sections: readonly string[]): NavMainLinkItem[] => {
  const links = new Map(linksOf(groups).map((item) => [sectionOf(item.url), item]));
  return sections.flatMap((section) => links.get(section) ?? []);
};

/**
 * Разделы, которые телефон держит под большим пальцем: их выбирают в «Настройки › Внешний вид», остальные
 * открывает «Меню» в шапке.
 */
export function usePhoneTabs(groups: readonly NavGroup[], panel: Panel): NavMainLinkItem[] {
  return phoneTabs(
    groups,
    useAppearance((state) => tabsOf(state.appearance.phone_tabs, panel)),
  );
}

/** Раздел, которому принадлежит открытая страница; undefined — страница вне меню. */
export const activeLink = (groups: readonly NavGroup[], pathname: string, panel: Panel): NavMainLinkItem | undefined =>
  linksOf(groups).find((item) => isLinkActive(item, pathname, panel));
