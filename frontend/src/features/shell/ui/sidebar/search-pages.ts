import type { Panel } from "@/lib/panel";

import { adminSidebarItems } from "../admin-navigation";
import { type NavGroup, type NavMainItem, type ShellT, userPanelItems } from "../navigation";
import { storePanelItems } from "../store-navigation";

export type SearchItem = {
  id: string;
  group: string;
  label: string;
  url: string;
  icon?: NavMainItem["icon"];
  disabled?: boolean;
  newTab?: boolean;
};

function getSearchItems(groups: NavGroup[], defaultGroup: string): SearchItem[] {
  const groupLabels = new Set(groups.flatMap((group) => (group.label ? [group.label] : [])));
  const getSubItemGroup = (groupLabel: string | undefined, itemTitle: string) =>
    groupLabels.has(itemTitle) ? (groupLabel ?? defaultGroup) : itemTitle;

  return groups.flatMap((group) =>
    group.items.flatMap((item) => {
      if (item.subItems) {
        return item.subItems.map((sub) => ({
          id: sub.id,
          group: getSubItemGroup(group.label, item.title),
          label: sub.title,
          url: sub.url,
          icon: item.icon,
          disabled: sub.disabled,
          newTab: sub.newTab,
        }));
      }
      return [
        {
          id: item.id,
          group: group.label ?? defaultGroup,
          label: item.title,
          url: item.url,
          icon: item.icon,
          disabled: item.disabled,
          newTab: item.newTab,
        },
      ];
    }),
  );
}

/** Every page of a panel, grouped as in its sidebar; pages outside any group fall under "Pages". */
export function panelSearchItems(panel: Panel, t: ShellT, extraGroups: NavGroup[] = []): SearchItem[] {
  const pages = t("search.pagesGroup");
  if (panel === "admin") return getSearchItems(adminSidebarItems, pages);
  const own = panel === "store" ? storePanelItems : userPanelItems(t);
  if (extraGroups.length === 0) return getSearchItems(own, pages);
  return [...getSearchItems(extraGroups, pages), ...getSearchItems(own, pages)];
}

export function groupBy(items: SearchItem[]) {
  const groups = [...new Set(items.map((item) => item.group))];
  return groups.map((group) => ({ group, items: items.filter((item) => item.group === group) }));
}

export function itemMatches(item: SearchItem, query: string) {
  const needle = query.trim().toLocaleLowerCase();
  return !item.disabled && `${item.label} ${item.group}`.toLocaleLowerCase().includes(needle);
}
