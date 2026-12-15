"use client";

import type { ReactNode } from "react";

import { CalendarDays, CircleUserRound } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

import { mailRoute, type SidePanel, useSidePanel } from "../model/mail-route";
import { SearchBar } from "./list/search-bar";

/** Над письмами, как в Timeweb: поиск по всей почте и кнопки календаря и контактов справа. */
export function TopBar() {
  const t = useTranslations("mailPanels.top");
  const open = useSidePanel();
  const toggle = (panel: SidePanel, label: string, icon: ReactNode) => (
    <Button
      variant={open === panel ? "secondary" : "ghost"}
      size="sm"
      aria-pressed={open === panel}
      onClick={() => mailRoute.togglePanel(panel)}
      title={label}
    >
      {icon}
      <span className="hidden md:inline">{label}</span>
    </Button>
  );
  return (
    <div className="flex items-center gap-2 border-b px-3 py-2">
      <div className="min-w-0 flex-1">
        <SearchBar />
      </div>
      <div className="flex shrink-0 items-center gap-1">
        {toggle("calendar", t("calendar"), <CalendarDays data-icon="inline-start" />)}
        {toggle("contacts", t("contacts"), <CircleUserRound data-icon="inline-start" />)}
      </div>
    </div>
  );
}
