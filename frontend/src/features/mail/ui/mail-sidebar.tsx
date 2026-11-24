"use client";

import { AtSign, PenLine } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { useDirection } from "@/components/ui/direction";
import { Separator } from "@/components/ui/separator";
import { useSidebar } from "@/components/ui/sidebar";
import { SidebarMenu, SidebarMenuBadge, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar-menu";
import { Sidebar } from "@/components/ui/sidebar-panel";
import { SidebarContent, SidebarGroup, SidebarGroupLabel, SidebarHeader } from "@/components/ui/sidebar-sections";

import { emptyCompose } from "../domain/compose";
import type { MailFolderView } from "../domain/mail";
import { useMailboxAccount, useMailFolders } from "../model/account-mail";
import { useCompose } from "../model/compose-store";
import { useFolder } from "../model/use-mail";
import { ComposeMail } from "./compose-mail";
import { type MailNavItem, mailNavigation } from "./mail-navigation";

export function MailSidebar() {
  const t = useTranslations("mail");
  const { state } = useSidebar();
  const isCollapsed = state === "collapsed";
  const mailbox = useMailboxAccount();
  const address = mailbox.data?.address ?? "…";
  const folders = useMailFolders();
  const [folder, setFolder] = useFolder();
  const compose = useCompose();
  const byRole = new Map((folders.data ?? []).map((item) => [item.role, item]));
  const countOf = (id: MailFolderView) => {
    if (id === "priority") return undefined;
    const found = byRole.get(id);
    if (!found) return undefined;
    const count = id === "inbox" ? found.unread : found.total;
    return count || undefined;
  };
  // The sidebar sits where reading starts: on the right in a right-to-left language.
  const side = useDirection() === "rtl" ? "right" : "left";

  return (
    <Sidebar
      side={side}
      collapsible="icon"
      className="absolute inset-y-0 h-full **:data-[sidebar=sidebar]:bg-background"
    >
      <SidebarHeader className="gap-3 py-3 pb-1">
        <div className="flex min-w-0 items-center gap-2 px-1" dir="ltr">
          <AtSign className="size-4 shrink-0 text-muted-foreground" />
          <span className="truncate font-medium text-sm">{address}</span>
        </div>

        <Separator />

        <Button
          size={isCollapsed ? "icon-sm" : "sm"}
          variant="outline"
          className="group-data-[state=expanded]:w-full"
          onClick={() => compose.openCompose(emptyCompose())}
        >
          <PenLine data-icon="inline-start" />
          <span className="group-data-[state=collapsed]:hidden">{t("sidebar.newEmail")}</span>
        </Button>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarMenu className="gap-1">
            {mailNavigation.navMain.map((nav) => (
              <NavItem
                key={nav.id}
                nav={nav}
                count={countOf(nav.id)}
                active={folder === nav.id}
                onSelect={() => setFolder(nav.id)}
              />
            ))}
          </SidebarMenu>
        </SidebarGroup>

        <SidebarGroup>
          <SidebarGroupLabel className="font-normal text-sm">{t("sidebar.folders")}</SidebarGroupLabel>
          <SidebarMenu className="gap-1">
            {mailNavigation.folders.map((nav) => (
              <NavItem
                key={nav.id}
                nav={nav}
                count={countOf(nav.id)}
                active={folder === nav.id}
                onSelect={() => setFolder(nav.id)}
              />
            ))}
          </SidebarMenu>
        </SidebarGroup>
      </SidebarContent>
      <ComposeMail />
    </Sidebar>
  );
}

function NavItem({
  nav,
  count,
  active,
  onSelect,
}: {
  nav: MailNavItem;
  count: number | undefined;
  active: boolean;
  onSelect: () => void;
}) {
  const t = useTranslations("mail.nav");
  const format = useFormatter();
  const title = t(nav.id);

  return (
    <SidebarMenuItem>
      <SidebarMenuButton className="[&_svg]:size-3.5" size="sm" isActive={active} tooltip={title} onClick={onSelect}>
        <nav.icon />
        <span className="font-medium">{title}</span>
      </SidebarMenuButton>
      {count === undefined ? null : <SidebarMenuBadge className="font-medium">{format.number(count)}</SidebarMenuBadge>}
    </SidebarMenuItem>
  );
}
