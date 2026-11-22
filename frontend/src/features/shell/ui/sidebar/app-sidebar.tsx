"use client";

import type { ReactNode } from "react";

import { useTranslations } from "use-intl";

import { useDirection } from "@/components/ui/direction";
import { Sidebar } from "@/components/ui/sidebar-panel";
import { SidebarContent, SidebarFooter, SidebarHeader } from "@/components/ui/sidebar-sections";
import { AdminMenu } from "@/features/admin-sign-in/ui/admin-menu";
import { useSidebarPreferences } from "@/features/preferences/model/preferences-provider";
import type { Panel } from "@/lib/panel";

import { panelHomeUrls } from "../../domain/panel";
import { adminSidebarItems } from "../admin-navigation";
import { type NavGroup, userPanelItems } from "../navigation";
import { storePanelItems } from "../store-navigation";
import { NavMain } from "./nav-main";
import { NavUser } from "./nav-user";
import { SidebarBrand } from "./sidebar-brand";
import { SidebarSearch } from "./sidebar-search";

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
  return (
    <>
      <SidebarHeader>
        <SidebarBrand homeUrl={homeUrl} switcher={switcher} mark={mark} />
        <SidebarSearch panel={panel} extraGroups={searchGroups} />
      </SidebarHeader>
      <SidebarContent>
        <NavMain items={items} homeUrl={homeUrl} />
      </SidebarContent>
      <SidebarFooter>{footer}</SidebarFooter>
    </>
  );
}

/** The user panel's sidebar: the personal tools, with no workspace switch on top. */
function UserPanelParts() {
  const t = useTranslations("shell");
  return (
    <SidebarParts panel="dashboard" homeUrl={panelHomeUrls.dashboard} items={userPanelItems(t)} footer={<NavUser />} />
  );
}

/** The shop platform's sidebar: suppliers and the market instead of shops and the supplier's own products. */
function StorePanelParts() {
  return (
    <SidebarParts
      panel="store"
      homeUrl={panelHomeUrls.store}
      items={storePanelItems}
      footer={<NavUser panel="store" />}
    />
  );
}

export function AppSidebar({ panel, ...props }: React.ComponentProps<typeof Sidebar> & { panel: Panel }) {
  const synced = useSidebarPreferences();
  const variant = synced ? synced.variant : props.variant;
  const collapsible = synced ? synced.collapsible : props.collapsible;
  // The sidebar sits where reading starts: on the right in a right-to-left language.
  const side = useDirection() === "rtl" ? "right" : "left";

  let content = (
    <SidebarParts panel={panel} homeUrl={panelHomeUrls[panel]} items={adminSidebarItems} footer={<AdminMenu />} />
  );
  if (panel === "dashboard") content = <UserPanelParts />;
  else if (panel === "store") content = <StorePanelParts />;

  return (
    <Sidebar {...props} side={side} variant={variant} collapsible={collapsible}>
      {content}
    </Sidebar>
  );
}
