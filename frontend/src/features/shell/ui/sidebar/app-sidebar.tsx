"use client";

import { type ReactNode, useEffect } from "react";

import { useTranslations } from "use-intl";

import { useDirection } from "@/components/ui/direction";
import { useSidebar } from "@/components/ui/sidebar";
import { Sidebar } from "@/components/ui/sidebar-panel";
import { SidebarContent, SidebarFooter, SidebarHeader } from "@/components/ui/sidebar-sections";
import { AdminMenu } from "@/features/admin-sign-in/ui/admin-menu";
import { useSidebarPreferences } from "@/features/preferences/model/preferences-provider";
import { useModules } from "@/features/settings/model/modules-store";
import { usePathname } from "@/lib/navigation";
import type { Panel } from "@/lib/panel";

import { panelHomeUrls } from "../../domain/panel";
import { type NavigationCounts, useNavigationCounts } from "../../model/navigation-counts";
import { useNotificationSound } from "../../model/use-notification-sound";
import { adminSidebarItems } from "../admin-navigation";
import { type NavGroup, userPanelItems, withEnabledModules } from "../navigation";
import { storePanelItems } from "../store-navigation";
import { NavMain } from "./nav-main";
import { NavUser } from "./nav-user";
import { SidebarBrand } from "./sidebar-brand";
import { SidebarSearch } from "./sidebar-search";
import { SidebarStorageMeter } from "./sidebar-storage-meter";

type SidebarPartsProps = {
  panel: Panel;
  homeUrl: string;
  items: NavGroup[];
  searchGroups?: NavGroup[];
  switcher?: ReactNode;
  mark?: ReactNode;
  /** Низ панели: человек со своим меню в панели /app, администратор с выходом в админке. */
  footer: ReactNode;
};

function SidebarParts({ panel, homeUrl, items, searchGroups, switcher, mark, footer }: SidebarPartsProps) {
  const pathname = usePathname();
  return (
    <>
      <SidebarHeader>
        <SidebarBrand homeUrl={homeUrl} switcher={switcher} mark={mark} />
        <SidebarSearch panel={panel} extraGroups={searchGroups} />
      </SidebarHeader>
      <SidebarContent>
        <NavMain items={items} homeUrl={homeUrl} />
      </SidebarContent>
      <SidebarFooter>
        {pathname.includes("/file-manager") ? <SidebarStorageMeter /> : null}
        {footer}
      </SidebarFooter>
    </>
  );
}

function withCounts(items: NavGroup[], counts: NavigationCounts): NavGroup[] {
  return items.map((group) => ({
    ...group,
    items: group.items.map((item) => {
      const count = counts[item.id] ?? 0;
      return count > 0 ? { ...item, count } : item;
    }),
  }));
}

/** The user panel's sidebar: the personal tools, with no workspace switch on top. */
function UserPanelParts({ counts }: { counts: NavigationCounts }) {
  const t = useTranslations("shell");
  const modules = useModules("dashboard");
  return (
    <SidebarParts
      panel="dashboard"
      homeUrl={panelHomeUrls.dashboard}
      items={withCounts(withEnabledModules(userPanelItems(t), modules), counts)}
      footer={<NavUser />}
    />
  );
}

/** The shop platform's sidebar: suppliers and the market instead of shops and the supplier's own products. */
function StorePanelParts({ counts }: { counts: NavigationCounts }) {
  const modules = useModules("store");
  return (
    <SidebarParts
      panel="store"
      homeUrl={panelHomeUrls.store}
      items={withCounts(withEnabledModules(storePanelItems, modules), counts)}
      footer={<NavUser panel="store" />}
    />
  );
}

export function AppSidebar({ panel, ...props }: React.ComponentProps<typeof Sidebar> & { panel: Panel }) {
  const { counts, ready } = useNavigationCounts(panel);
  useNotificationSound(counts, panel, ready);
  const synced = useSidebarPreferences();
  const { setOpenMobile } = useSidebar();
  const pathname = usePathname();
  const variant = synced ? synced.variant : props.variant;
  const collapsible = synced ? synced.collapsible : props.collapsible;
  // The sidebar sits where reading starts: on the right in a right-to-left language.
  const side = useDirection() === "rtl" ? "right" : "left";

  // На телефоне и планшете меню закрывается само после перехода на выбранный экран.
  useEffect(() => {
    if (pathname) setOpenMobile(false);
  }, [pathname, setOpenMobile]);

  let content = (
    <SidebarParts
      panel={panel}
      homeUrl={panelHomeUrls[panel]}
      items={withCounts(adminSidebarItems, counts)}
      footer={<AdminMenu />}
    />
  );
  if (panel === "dashboard") content = <UserPanelParts counts={counts} />;
  else if (panel === "store") content = <StorePanelParts counts={counts} />;

  return (
    <Sidebar {...props} side={side} variant={variant} collapsible={collapsible}>
      {content}
    </Sidebar>
  );
}
