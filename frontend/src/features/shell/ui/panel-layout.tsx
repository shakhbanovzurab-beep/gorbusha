import { lazy, type ReactNode, Suspense } from "react";

import { cn } from "cn";

import { SidebarProvider } from "@/components/ui/sidebar";
import { SidebarInset } from "@/components/ui/sidebar-panel";
import { PLATFORM_CONTEXT } from "@/features/leo/domain/context";
import { AgentLeo } from "@/features/leo/ui/agent-leo";
import { readSidebarPreferences } from "@/features/preferences/domain/sidebar-preferences";
import { LayoutControls } from "@/features/preferences/ui/layout-controls";
import { AppRuntime } from "@/features/pwa/ui/app-runtime";
import { StreamerBadge } from "@/features/settings/ui/appearance/streamer-badge";
import { SettingsDialog } from "@/features/settings/ui/settings-dialog";
import { readClientCookie } from "@/lib/cookie.client";
import type { Panel } from "@/lib/panel";
import { PanelProvider } from "@/lib/panel-context";

import { HeaderSidebarTrigger } from "./header/header-sidebar-trigger";
import { HeaderToday } from "./header/header-today";
import { AppSidebar } from "./sidebar/app-sidebar";
import { UserPanelLeo } from "./user-panel-leo";

const PwaInstallBanner = lazy(() =>
  import("@/features/pwa/ui/pwa-install-banner").then((module) => ({ default: module.PwaInstallBanner })),
);

export function PanelLayout({ panel, children }: Readonly<{ panel: Panel; children: ReactNode }>) {
  const defaultOpen = readClientCookie("sidebar_state") !== "false";
  const { variant, collapsible } = readSidebarPreferences(readClientCookie);

  return (
    <PanelProvider panel={panel}>
      <SidebarProvider
        defaultOpen={defaultOpen}
        style={
          {
            "--sidebar-width": "calc(var(--spacing) * 68)",
          } as React.CSSProperties
        }
      >
        <AppSidebar panel={panel} variant={variant} collapsible={collapsible} />
        <SidebarInset
          className={cn(
            "[html[data-content-layout=centered]_&>*]:mx-auto",
            "[html[data-content-layout=centered]_&>*]:w-full",
            "[html[data-content-layout=centered]_&>*]:max-w-screen-2xl",
            "peer-data-[variant=inset]:border",
            // i18n-ignore: SidebarInset (components/ui) sets physical margins for a left sidebar; this mirrors them.
            "rtl:md:peer-data-[variant=inset]:peer-data-[state=collapsed]:mr-2 rtl:md:peer-data-[variant=inset]:mr-0 rtl:md:peer-data-[variant=inset]:ml-2",
            "[--dashboard-header-height:--spacing(12)]",
            "min-w-0 overflow-x-clip",
          )}
        >
          <header
            className={cn(
              "flex h-12 shrink-0 items-center gap-2 border-b transition-[width,height] ease-linear group-has-data-[collapsible=icon]/sidebar-wrapper:h-12",
              // Handle sticky navbar style with conditional classes so blur, background, z-index, and rounded corners remain consistent across all SidebarVariant layouts.
              "[html[data-navbar-style=sticky]_&]:sticky [html[data-navbar-style=sticky]_&]:top-0 [html[data-navbar-style=sticky]_&]:z-50 [html[data-navbar-style=sticky]_&]:overflow-hidden [html[data-navbar-style=sticky]_&]:rounded-t-[inherit] [html[data-navbar-style=sticky]_&]:bg-background/50 [html[data-navbar-style=sticky]_&]:backdrop-blur-md",
            )}
          >
            <div className="relative flex w-full items-center justify-between px-4 lg:px-6">
              <div className="flex items-center gap-1 lg:gap-2">
                <HeaderSidebarTrigger collapsible={collapsible} />
              </div>
              <div className="absolute left-1/2 hidden -translate-x-1/2 sm:flex">
                <HeaderToday />
              </div>
              <div className="flex items-center gap-2">
                <StreamerBadge />
                <LayoutControls />
              </div>
            </div>
          </header>
          {/* Pages can set data-content-padding="false" to render full-bleed app layouts. */}
          <div className="min-h-0 min-w-0 flex-1 overflow-x-hidden p-4 has-data-[content-padding=false]:p-0 md:p-6 md:has-data-[content-padding=false]:p-0">
            <Suspense fallback={null}>
              <PwaInstallBanner />
            </Suspense>
            {children}
          </div>
        </SidebarInset>
        {/* Leo в админке работает на платформе для её оператора (AG-D5); в магазине — как в личном кабинете. */}
        {panel === "dashboard" || panel === "store" ? <UserPanelLeo /> : <AgentLeo context={PLATFORM_CONTEXT} />}
        <SettingsDialog />
        <AppRuntime />
      </SidebarProvider>
    </PanelProvider>
  );
}
