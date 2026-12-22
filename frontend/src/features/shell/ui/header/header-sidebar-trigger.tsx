"use client";

import { Menu } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { useSidebar } from "@/components/ui/sidebar";
import type { SidebarPreferences } from "@/features/preferences/domain/sidebar-preferences";
import { useSidebarPreferences } from "@/features/preferences/model/preferences-provider";

import { SidebarToggleButton } from "../sidebar/sidebar-toggle-button";

/** «Меню» телефона: боковая панель со всеми разделами, в том числе с теми, которых нет на нижней панели. */
function PhoneMenuButton() {
  const t = useTranslations("shell");
  const { openMobile, setOpenMobile } = useSidebar();
  return (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      aria-label={t("sidebar.menu")}
      aria-haspopup="dialog"
      aria-expanded={openMobile}
      onClick={() => setOpenMobile(true)}
      className="-ms-2 md:hidden"
    >
      <Menu className="size-5" aria-hidden="true" />
    </Button>
  );
}

/**
 * The header's way into the sidebar, shown only when the sidebar can't offer its own: the menu button on a phone,
 * the toggle on a tablet or when the sidebar is fully hidden (offcanvas). In every other state the toggle lives in
 * the sidebar itself.
 */
export function HeaderSidebarTrigger({ collapsible }: { collapsible: SidebarPreferences["collapsible"] }) {
  const { state, isMobile } = useSidebar();
  const mode = useSidebarPreferences()?.collapsible ?? collapsible;

  if (!isMobile && !(state === "collapsed" && mode === "offcanvas")) return null;
  return (
    <>
      <PhoneMenuButton />
      <SidebarToggleButton direction="open" className="-ms-1 max-md:hidden" />
    </>
  );
}
