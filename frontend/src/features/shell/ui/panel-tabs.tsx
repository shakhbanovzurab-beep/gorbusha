"use client";

import { cn } from "cn";
import { useTranslations } from "use-intl";

import { Link, usePathname } from "@/lib/navigation";
import type { Panel } from "@/lib/panel";

import type { NavGroup } from "./navigation";
import { isLinkActive, usePhoneTabs } from "./panel-navigation";
import { phoneTabClass } from "./phone-tab-class";

function TabCount({ count }: { count: number | undefined }) {
  if (!count) return null;
  return (
    <span className="absolute start-1/2 -top-1.5 ms-1.5 min-w-4 rounded-full bg-primary px-1 text-center font-semibold text-[10px] text-primary-foreground leading-4 ring-2 ring-background">
      {count > 99 ? "99+" : count}
    </span>
  );
}

/**
 * Нижняя панель телефона: до пяти выбранных разделов, остальные — в «Меню» в шапке. На планшете и десктопе её нет — там
 * работает боковая панель. Место под неё считает styles/app-shell.css, как только она появляется на странице.
 * Столбцы — по ширине подписей: длинное название забирает место у коротких, а не обрезается.
 */
export function PanelTabs({ panel, groups }: { panel: Panel; groups: readonly NavGroup[] }) {
  const t = useTranslations("shell");
  const pathname = usePathname();
  const tabs = usePhoneTabs(groups, panel);
  if (tabs.length === 0) return null;

  return (
    <nav
      data-slot="panel-tabs"
      aria-label={t("nav.mainGroup")}
      className="fixed inset-x-0 bottom-0 z-40 grid auto-cols-auto grid-flow-col border-t bg-background/90 px-[max(0.25rem,var(--safe-left))] pb-(--safe-bottom) backdrop-blur-lg md:hidden"
    >
      {tabs.map((tab) => {
        const active = isLinkActive(tab, pathname, panel);
        const Icon = tab.icon;
        return (
          <Link
            key={tab.id}
            href={tab.url}
            prefetch={false}
            aria-current={active ? "page" : undefined}
            className={cn(phoneTabClass, active ? "font-medium text-foreground" : "text-muted-foreground")}
          >
            <span className="relative">
              {Icon ? <Icon strokeWidth={active ? 2.25 : 1.75} aria-hidden="true" /> : null}
              <TabCount count={tab.count} />
            </span>
            <span className="max-w-full truncate">{tab.title}</span>
          </Link>
        );
      })}
    </nav>
  );
}
