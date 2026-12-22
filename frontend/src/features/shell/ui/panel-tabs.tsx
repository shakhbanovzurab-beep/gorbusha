"use client";

import { cn } from "cn";
import { Menu } from "lucide-react";
import { useTranslations } from "use-intl";

import { useSidebar } from "@/components/ui/sidebar";
import { Link, usePathname } from "@/lib/navigation";
import type { Panel } from "@/lib/panel";

import type { NavGroup } from "./navigation";
import { isLinkActive, phoneTabs } from "./panel-navigation";

const TAB =
  "flex h-14 min-w-0 flex-col items-center justify-center gap-1 text-[11px] leading-none outline-none transition-colors focus-visible:bg-muted active:bg-muted/60 [&_svg]:size-5";

function TabCount({ count }: { count: number | undefined }) {
  if (!count) return null;
  return (
    <span className="absolute start-1/2 -top-1.5 ms-1.5 min-w-4 rounded-full bg-primary px-1 text-center font-semibold text-[10px] text-primary-foreground leading-4 ring-2 ring-background">
      {count > 99 ? "99+" : count}
    </span>
  );
}

/**
 * Нижняя панель телефона: четыре главных раздела и «Меню» с остальными. На планшете и десктопе её нет — там работает
 * боковая панель. Место под неё считает styles/app-shell.css, как только она появляется на странице.
 */
export function PanelTabs({ panel, groups }: { panel: Panel; groups: readonly NavGroup[] }) {
  const t = useTranslations("shell");
  const pathname = usePathname();
  const { openMobile, setOpenMobile } = useSidebar();
  const tabs = phoneTabs(groups, panel);
  const elsewhere = !tabs.some((tab) => isLinkActive(tab, pathname, panel));

  return (
    <nav
      data-slot="panel-tabs"
      aria-label={t("nav.mainGroup")}
      className="fixed inset-x-0 bottom-0 z-40 grid auto-cols-fr grid-flow-col border-t bg-background/90 px-[max(0.25rem,var(--safe-left))] pb-(--safe-bottom) backdrop-blur-lg md:hidden"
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
            className={cn(TAB, active ? "font-medium text-foreground" : "text-muted-foreground")}
          >
            <span className="relative">
              {Icon ? <Icon strokeWidth={active ? 2.25 : 1.75} aria-hidden="true" /> : null}
              <TabCount count={tab.count} />
            </span>
            <span className="max-w-full truncate">{tab.title}</span>
          </Link>
        );
      })}
      <button
        type="button"
        aria-haspopup="dialog"
        aria-expanded={openMobile}
        onClick={() => setOpenMobile(true)}
        className={cn(TAB, elsewhere ? "font-medium text-foreground" : "text-muted-foreground")}
      >
        <Menu strokeWidth={elsewhere ? 2.25 : 1.75} aria-hidden="true" />
        <span className="max-w-full truncate">{t("sidebar.menu")}</span>
      </button>
    </nav>
  );
}
