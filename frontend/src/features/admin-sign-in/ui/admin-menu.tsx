"use client";

import { LogOut } from "lucide-react";

import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar-menu";

import { useAdminSignOut } from "../model/admin-session";

/** Низ боковой панели админки: администратор — не аккаунт человека, поэтому вместо профиля только выход. */
export function AdminMenu() {
  const signOut = useAdminSignOut();
  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <SidebarMenuButton onClick={signOut}>
          <LogOut aria-hidden="true" />
          Выйти
        </SidebarMenuButton>
      </SidebarMenuItem>
    </SidebarMenu>
  );
}
