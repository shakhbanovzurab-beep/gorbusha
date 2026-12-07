"use client";

import { EllipsisVertical, LifeBuoy, LogOut, Settings } from "lucide-react";
import { useTranslations } from "use-intl";

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";
import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar-menu";
import { portalRoleOfPanel } from "@/features/identity/domain/portal-role";
import { useMe } from "@/features/identity/model/session-store";
import { useSignOut } from "@/features/identity/model/use-sign-out";
import { useAccount } from "@/features/settings/model/account";
import { useOpenSettings } from "@/features/settings/model/dialog-store";
import { Link } from "@/lib/navigation";
import type { Panel } from "@/lib/panel";
import { getInitials } from "@/lib/utils";

/** Человек в низу панели /app: настройки, язык, тариф, поддержка и выход. */
export function NavUser({ panel = "dashboard" }: { panel?: Panel }) {
  const t = useTranslations("shell");
  const signOut = useSignOut();
  // The signed-in person; the panel's guard has loaded them before the shell renders.
  const me = useMe();
  const role = portalRoleOfPanel(panel);
  const account = useAccount(role);
  const personal = me?.display_name || me?.full_name || "";
  const name = role === null ? personal : (account.data?.name ?? personal);
  const email = me?.email ?? "";
  const avatar = role === null ? (me?.avatar_url ?? "") : (account.data?.avatar_url ?? "");

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <SidebarMenuButton
              size="lg"
              className="data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
            >
              <Avatar className="h-8 w-8 rounded-lg">
                <AvatarImage src={avatar || undefined} alt={name} />
                <AvatarFallback className="rounded-lg">{getInitials(name)}</AvatarFallback>
              </Avatar>
              <div className="grid flex-1 text-start text-sm leading-tight">
                <span className="truncate font-medium">{name}</span>
                <span className="truncate text-muted-foreground text-xs">{email}</span>
              </div>
              <EllipsisVertical className="ms-auto size-4" />
            </SidebarMenuButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className="w-(--radix-dropdown-menu-trigger-width) min-w-56 rounded-lg"
            side="top"
            align="start"
            sideOffset={4}
          >
            <DropdownMenuLabel className="p-0 font-normal">
              <div className="flex items-center gap-2 px-1 py-1.5 text-start text-sm">
                <Avatar className="h-8 w-8 rounded-lg">
                  <AvatarImage src={avatar || undefined} alt={name} />
                  <AvatarFallback className="rounded-lg">{getInitials(name)}</AvatarFallback>
                </Avatar>
                <div className="grid flex-1 text-start text-sm leading-tight">
                  <span className="truncate font-medium">{name}</span>
                  <span className="truncate text-muted-foreground text-xs">{email}</span>
                </div>
              </div>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <UserPanelItems panel={panel} />
            <DropdownMenuItem onSelect={signOut}>
              <LogOut className="rtl:-scale-x-100" />
              {t("userMenu.logOut")}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  );
}

/** Account items of the user panel; the shop panel keeps only what belongs to the shop's own account. */
function UserPanelItems({ panel }: { panel: Panel }) {
  const t = useTranslations("shell");
  const openSettings = useOpenSettings();

  if (panel === "store") {
    return (
      <>
        <DropdownMenuGroup>
          <DropdownMenuItem onSelect={() => openSettings()}>
            <Settings />
            {t("userMenu.settings")}
          </DropdownMenuItem>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem asChild>
            <Link href="/store/support">
              <LifeBuoy />
              {t("userMenu.support")}
            </Link>
          </DropdownMenuItem>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
      </>
    );
  }

  return (
    <>
      <DropdownMenuGroup>
        <DropdownMenuItem onSelect={() => openSettings()}>
          <Settings />
          {t("userMenu.settings")}
        </DropdownMenuItem>
      </DropdownMenuGroup>
      <DropdownMenuSeparator />
      <DropdownMenuGroup>
        <DropdownMenuItem asChild>
          <Link href="/app/support">
            <LifeBuoy />
            {t("userMenu.support")}
          </Link>
        </DropdownMenuItem>
      </DropdownMenuGroup>
      <DropdownMenuSeparator />
    </>
  );
}
