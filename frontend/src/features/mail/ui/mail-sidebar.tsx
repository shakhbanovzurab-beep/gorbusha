"use client";

import { useEffect } from "react";

import { AtSign, PenLine, X } from "lucide-react";
import { toast } from "sonner";
import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { useDirection } from "@/components/ui/direction";
import { Separator } from "@/components/ui/separator";
import { useSidebar } from "@/components/ui/sidebar";
import { SidebarMenu, SidebarMenuBadge, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar-menu";
import { Sidebar } from "@/components/ui/sidebar-panel";
import { SidebarContent, SidebarGroup, SidebarHeader } from "@/components/ui/sidebar-sections";

import { emptyDraft } from "../domain/compose";
import { samePlace } from "../domain/places";
import { mailRoute, useMailPlace } from "../model/mail-route";
import { useCounts, useFolders, useMailbox } from "../model/queries";
import { openDraft } from "../model/use-draft-sync";
import { PLACES } from "./places-nav";
import { SidebarFolders } from "./sidebar/sidebar-folders";
import { SidebarLabels } from "./sidebar/sidebar-labels";

export function MailSidebar() {
  const t = useTranslations("mail");
  const shell = useTranslations("shell");
  const format = useFormatter();
  const { state, isMobile, setOpenMobile } = useSidebar();
  const mailbox = useMailbox();
  const counts = useCounts();
  const folders = useFolders();
  const place = useMailPlace();
  const inboxUnread = folders.data?.find((item) => item.role === "inbox")?.unread ?? 0;
  // Панель стоит там, где начинается чтение: справа в языках справа налево.
  const side = useDirection() === "rtl" ? "right" : "left";

  // На телефоне и планшете выбор папки или метки закрывает выдвижное меню.
  useEffect(() => {
    if (isMobile && place) setOpenMobile(false);
  }, [isMobile, place, setOpenMobile]);

  const compose = () => {
    setOpenMobile(false);
    openDraft(emptyDraft()).catch(() => toast.error(t("toasts.actionFailed")));
  };

  return (
    <Sidebar side={side} collapsible="icon" className="absolute inset-y-0 h-full **:data-[sidebar=sidebar]:bg-muted/40">
      <SidebarHeader className="gap-3 py-3 pb-1">
        <div className="flex min-w-0 items-center gap-2 px-1 group-data-[state=collapsed]:hidden">
          <AtSign className="size-4 shrink-0 text-muted-foreground" aria-hidden />
          <span className="min-w-0 flex-1 truncate font-medium text-sm" dir="ltr">
            {mailbox.data?.address ?? "…"}
          </span>
          {isMobile ? (
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              className="shrink-0"
              aria-label={shell("sidebar.close")}
              title={shell("sidebar.close")}
              onClick={() => setOpenMobile(false)}
            >
              <X />
            </Button>
          ) : null}
        </div>
        <Button
          size={state === "collapsed" ? "icon-sm" : "lg"}
          className="group-data-[state=expanded]:w-full"
          onClick={compose}
          disabled={mailbox.data?.status !== "ready"}
          aria-label={t("sidebar.newEmail")}
        >
          <PenLine data-icon="inline-start" />
          <span className="group-data-[state=collapsed]:hidden">{t("sidebar.newEmail")}</span>
        </Button>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarMenu className="gap-0.5">
            {PLACES.map((item) => {
              const count = counts.data && item.count ? item.count(counts.data, inboxUnread) : 0;
              const title = t(`nav.${item.id}`);
              return (
                <SidebarMenuItem key={item.id}>
                  <SidebarMenuButton
                    isActive={samePlace(place, item.place)}
                    tooltip={title}
                    onClick={() => mailRoute.go(item.place)}
                  >
                    <item.icon className={item.id === "waiting" ? "text-primary" : undefined} />
                    <span className="font-medium text-sm">{title}</span>
                  </SidebarMenuButton>
                  {count > 0 ? (
                    <SidebarMenuBadge className="font-medium tabular-nums">{format.number(count)}</SidebarMenuBadge>
                  ) : null}
                </SidebarMenuItem>
              );
            })}
          </SidebarMenu>
        </SidebarGroup>
        <Separator className="mx-2 w-auto group-data-[state=collapsed]:hidden" />
        <SidebarLabels />
        <SidebarFolders />
      </SidebarContent>
    </Sidebar>
  );
}
