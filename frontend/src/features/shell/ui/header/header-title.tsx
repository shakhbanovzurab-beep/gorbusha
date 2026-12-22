"use client";

import { useTranslations } from "use-intl";

import { usePathname } from "@/lib/navigation";
import type { Panel } from "@/lib/panel";

import type { NavGroup } from "../navigation";
import { activeLink } from "../panel-navigation";

/** Название открытого раздела в шапке телефона, где боковая панель с подсветкой раздела скрыта. */
export function HeaderTitle({ panel, groups }: { panel: Panel; groups: readonly NavGroup[] }) {
  const t = useTranslations("shell");
  const upgrade = useTranslations("upgrade");
  const pathname = usePathname();
  // Поддержка и тарифы открываются из меню профиля, а не из боковой панели.
  const outsideMenu = (path: string) => {
    if (path.endsWith("/support")) return t("userMenu.support");
    return path.endsWith("/upgrade") ? upgrade("meta.title") : null;
  };
  const title = activeLink(groups, pathname, panel)?.title ?? outsideMenu(pathname);
  if (title === null) return null;
  // Заголовок страницы (h1) остаётся у самой страницы; здесь — только ориентир для глаза.
  return (
    <span aria-hidden="true" className="min-w-0 truncate font-semibold text-lg tracking-tight md:hidden">
      {title}
    </span>
  );
}
