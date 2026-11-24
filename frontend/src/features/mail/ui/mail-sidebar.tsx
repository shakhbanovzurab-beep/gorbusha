"use client";

import * as React from "react";

import { AtSign, PenLine } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { useDirection } from "@/components/ui/direction";
import { Separator } from "@/components/ui/separator";
import { useSidebar } from "@/components/ui/sidebar";
import { SidebarMenu, SidebarMenuBadge, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar-menu";
import { Sidebar } from "@/components/ui/sidebar-panel";
import { SidebarContent, SidebarGroup, SidebarGroupLabel, SidebarHeader } from "@/components/ui/sidebar-sections";

import { useMailboxAccount } from "../model/account-mail";
import { useMailItems } from "../model/mail-store";
import { ComposeMail } from "./compose-mail";
import { type MailNavItem, mailNavigation } from "./mail-navigation";

export function MailSidebar() {
  const t = useTranslations("mail");
  const { state } = useSidebar();
  const isCollapsed = state === "collapsed";
  const [composing, setComposing] = React.useState(false);
  const mailbox = useMailboxAccount();
  const address = mailbox.data?.address ?? "…";
  const mails = useMailItems();
  const unread = mails.filter((mail) => mail.folder === "inbox" && !mail.isRead).length;
  const priority = mails.filter((mail) => mail.folder === "inbox" && mail.isPriority && !mail.isRead).length;
  const drafts = mails.filter((mail) => mail.folder === "drafts").length;
  const navMain = mailNavigation.navMain.map((item) => {
    if (item.id === "inbox") return { ...item, count: unread };
    if (item.id === "priority") return { ...item, count: priority };
    return item;
  });
  const folders = mailNavigation.folders.map((item) =>
    item.id === "drafts" ? { ...item, count: drafts || undefined } : item,
  );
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
          onClick={() => setComposing(true)}
        >
          <PenLine data-icon="inline-start" />
          <span className="group-data-[state=collapsed]:hidden">{t("sidebar.newEmail")}</span>
        </Button>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarMenu className="gap-1">
            {navMain.map((nav) => (
              <NavItem key={nav.id} nav={nav} />
            ))}
          </SidebarMenu>
        </SidebarGroup>

        <SidebarGroup>
          <SidebarGroupLabel className="font-normal">{t("sidebar.folders")}</SidebarGroupLabel>
          <SidebarMenu className="gap-1">
            {folders.map((nav) => (
              <NavItem key={nav.id} nav={nav} />
            ))}
          </SidebarMenu>
        </SidebarGroup>
      </SidebarContent>
      <ComposeMail open={composing} onOpenChange={setComposing} />
    </Sidebar>
  );
}

function NavItem({ nav }: { nav: MailNavItem }) {
  const t = useTranslations("mail.nav");
  const format = useFormatter();
  const title = t(nav.id);

  return (
    <SidebarMenuItem>
      <SidebarMenuButton className="[&_svg]:size-3.5" size="sm" isActive={nav.isActive} tooltip={title}>
        <nav.icon />
        <span className="font-medium">{title}</span>
      </SidebarMenuButton>
      {nav.count === undefined ? null : (
        <SidebarMenuBadge className="font-medium">{format.number(nav.count)}</SidebarMenuBadge>
      )}
    </SidebarMenuItem>
  );
}
