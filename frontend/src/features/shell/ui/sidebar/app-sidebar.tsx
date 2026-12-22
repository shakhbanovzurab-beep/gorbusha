"use client";

import { useEffect } from "react";

import { useDirection } from "@/components/ui/direction";
import { useSidebar } from "@/components/ui/sidebar";
import { Sidebar } from "@/components/ui/sidebar-panel";
import { SidebarContent, SidebarFooter, SidebarHeader } from "@/components/ui/sidebar-sections";
import { AdminMenu } from "@/features/admin-sign-in/ui/admin-menu";
import { useSidebarPreferences } from "@/features/preferences/model/preferences-provider";
import { usePathname } from "@/lib/navigation";
import type { Panel } from "@/lib/panel";

import { panelHomeUrls } from "../../domain/panel";
import type { NavGroup } from "../navigation";
import { NavMain } from "./nav-main";
import { NavUser } from "./nav-user";
import { SidebarBrand } from "./sidebar-brand";
import { SidebarSearch } from "./sidebar-search";
import { SidebarStorageMeter } from "./sidebar-storage-meter";

/** Боковая панель; на телефоне и планшете — выдвижное меню. Разделы со счётчиками даёт рамка панели. */
export function AppSidebar({
  panel,
  groups,
  ...props
}: React.ComponentProps<typeof Sidebar> & { panel: Panel; groups: readonly NavGroup[] }) {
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

  return (
    <Sidebar {...props} side={side} variant={variant} collapsible={collapsible}>
      <SidebarHeader>
        <SidebarBrand homeUrl={panelHomeUrls[panel]} />
        <SidebarSearch panel={panel} />
      </SidebarHeader>
      <SidebarContent>
        <NavMain items={groups} homeUrl={panelHomeUrls[panel]} />
      </SidebarContent>
      <SidebarFooter>
        {pathname.includes("/file-manager") ? <SidebarStorageMeter /> : null}
        {panel === "admin" ? <AdminMenu /> : <NavUser panel={panel} />}
      </SidebarFooter>
    </Sidebar>
  );
}
