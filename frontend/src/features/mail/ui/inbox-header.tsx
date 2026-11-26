"use client";

import { cn } from "cn";
import { Ellipsis, RotateCcw, SlidersHorizontal } from "lucide-react";
import { useTranslations } from "use-intl";

import { dropdownKit } from "@/components/menu-kit";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Separator } from "@/components/ui/separator";
import { SidebarTrigger } from "@/components/ui/sidebar-panel";

import type { Mail, MailFolderView } from "../domain/mail";
import { MailMenuItems } from "./mail-menu";

/** Заголовок колонки входящих: название папки и действия над выбранным письмом. */
export function InboxHeader({
  folder,
  unreadOnly,
  isRefreshing,
  selectedMail,
  onToggleUnread,
  onRefresh,
}: {
  folder: MailFolderView;
  unreadOnly: boolean;
  isRefreshing: boolean;
  selectedMail: Mail | undefined;
  onToggleUnread: () => void;
  onRefresh: () => void;
}) {
  const t = useTranslations("mail");
  const common = useTranslations("common");

  return (
    <div className="flex items-center justify-between gap-4 px-2">
      <div className="flex items-center">
        <SidebarTrigger />
        <Separator orientation="vertical" className="ms-1 me-2 h-4 data-vertical:self-center" />
        <h1 className="font-medium text-xl leading-none">{t(`nav.${folder}`)}</h1>
      </div>
      <div className="flex items-center gap-2">
        <Button
          variant={unreadOnly ? "secondary" : "ghost"}
          size="icon-sm"
          aria-label={t("inbox.unreadOnly")}
          aria-pressed={unreadOnly}
          onClick={onToggleUnread}
        >
          <SlidersHorizontal />
        </Button>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={t("inbox.refresh")}
          disabled={isRefreshing}
          onClick={onRefresh}
        >
          <RotateCcw className={cn(isRefreshing && "motion-safe:animate-spin")} />
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={selectedMail ? common("actionsFor", { name: selectedMail.subject }) : t("inbox.noSelection")}
              disabled={!selectedMail}
            >
              <Ellipsis />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            {selectedMail ? <MailMenuItems kit={dropdownKit} mail={selectedMail} /> : null}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  );
}
