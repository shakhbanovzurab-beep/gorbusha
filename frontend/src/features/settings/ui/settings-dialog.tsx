"use client";

import { lazy, type ReactNode, Suspense } from "react";

import { cn } from "cn";
import {
  Bell,
  Blocks,
  CircleUser,
  CreditCard,
  KeyRound,
  type LucideIcon,
  Paintbrush,
  Shield,
  Wrench,
} from "lucide-react";
import { ThinkingOrb } from "thinking-orbs";
import { useTranslations } from "use-intl";

import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { ApiSettingsSection } from "@/features/api-access/ui/api-section";
import { useMe } from "@/features/identity/model/session-store";
import { usePollingResource } from "@/hooks/use-polling-resource";
import type { Panel } from "@/lib/panel";
import { usePanel } from "@/lib/panel-context";

import type { SettingsSection } from "../domain/sections";
import { useSettingsDialog } from "../model/dialog-store";
import { leoSettingsResource } from "../model/leo-settings";
import { AccountSection } from "./account/account-section";
import { AppearanceSection } from "./appearance/appearance-section";
import { BillingSection } from "./billing/billing-section";
import { ConnectorsSection } from "./connectors/connectors-section";
import { LeoSection } from "./leo/leo-section";
import { PrivacySection } from "./privacy/privacy-section";
import { SectionState } from "./section-state";
import { ToolsSection } from "./tools-section";

const NotificationsSection = lazy(() =>
  import("@/features/notifications/ui/notifications-section").then((module) => ({
    default: module.NotificationsSection,
  })),
);

/** Leo is shown as its orb, like everywhere else in the app; the rest use plain icons. */
const LeoOrb = () => (
  <span className="-m-0.5 flex size-5 shrink-0 [&_canvas]:size-5!" aria-hidden="true">
    <ThinkingOrb state="breathing" size={20} />
  </span>
);

/**
 * The sections in the order the navigation lists them, as Claude's settings do: the person (account, look,
 * notifications), then privacy and money, then the assistant and what it reaches, the developer's API last.
 * Their names come from the catalog.
 */
const SECTIONS: { id: SettingsSection; icon: LucideIcon | null }[] = [
  { id: "account", icon: CircleUser },
  { id: "appearance", icon: Paintbrush },
  { id: "notifications", icon: Bell },
  { id: "privacy", icon: Shield },
  { id: "billing", icon: CreditCard },
  { id: "leo", icon: null },
  { id: "connectors", icon: Blocks },
  { id: "tools", icon: Wrench },
  { id: "api", icon: KeyRound },
];

/** Sections a panel does not sell or does not run: the cabinet's tools stay, the rest goes. */
const HIDDEN_SECTIONS: Record<Panel, SettingsSection[]> = {
  dashboard: ["connectors", "billing"],
  store: ["connectors"],
  admin: ["billing", "tools", "api", "notifications"],
};

/**
 * Account и Privacy — данные identity, уже загруженные с сессией; разделы на предпочтениях ждут их,
 * остальные загружают своё сами.
 */
function SectionBody({ section, phoneBar }: { section: SettingsSection; phoneBar: ReactNode }) {
  const me = useMe();
  const panel = usePanel();
  if (section === "notifications") {
    return (
      <Suspense fallback={<Skeleton className="h-48 rounded-xl" />}>
        <NotificationsSection />
      </Suspense>
    );
  }
  if (section === "account" || section === "privacy") {
    if (me === null) return <Spinner className="mx-auto my-10" />;
    if (section === "account") return <AccountSection me={me} />;
    return <PrivacySection me={me} />;
  }
  if (section === "appearance") return <AppearanceSection>{phoneBar}</AppearanceSection>;
  if (section === "billing") return <BillingSection />;
  if (section === "connectors") return <ConnectorsSection />;
  if (section === "tools") return <ToolsSection />;
  if (section === "leo") return <LeoSettingsBody />;
  if (section === "api") return <ApiSettingsSection account={panel === "store" ? "store" : "supplier"} />;
  return null;
}

/** Settings › Leo, read from agent's own route. */
function LeoSettingsBody() {
  const settings = usePollingResource(leoSettingsResource);
  return (
    <SectionState state={settings} onRetry={() => void leoSettingsResource.refresh()}>
      {(data) => <LeoSection settings={data} />}
    </SectionState>
  );
}

/**
 * Settings in one dialog, like Claude's: sections at the start, the chosen one beside them. Changes save at once.
 * `phoneBar` edits the phone's bottom bar: the shell passes it in, because it owns the navigation.
 */
export function SettingsDialog({ phoneBar }: { phoneBar: ReactNode }) {
  const t = useTranslations("settings");
  const { section, open, close } = useSettingsDialog();
  const panel = usePanel();
  // У каждой панели свой набор разделов: магазин не ведёт команду, поставщик не платит за витрину.
  const hidden = HIDDEN_SECTIONS[panel];
  const sections = SECTIONS.filter((item) => !hidden.includes(item.id));
  const current = sections.find((s) => s.id === section) ?? sections[0];

  return (
    <Dialog open={section !== null} onOpenChange={(next) => (next ? undefined : close())}>
      <DialogContent className="flex h-[min(44rem,88dvh)] flex-col gap-0 overflow-hidden p-0 sm:max-w-4xl md:flex-row">
        <nav
          aria-label={t("dialog.sectionsLabel")}
          className="min-w-0 shrink-0 border-b bg-muted/40 p-2 pe-12 md:w-52 md:border-e md:border-b-0 md:p-3 md:pe-3"
        >
          <DialogTitle className="sr-only px-2 pt-1 pb-3 font-medium text-lg md:not-sr-only md:block">
            {t("dialog.title")}
          </DialogTitle>
          {/* На телефоне разделы — одна строка, которая листается вбок; рядом с содержимым они встают столбцом. */}
          <div className="no-scrollbar flex gap-0.5 overflow-x-auto overscroll-x-contain md:flex-col">
            {sections.map((item) => (
              <button
                key={item.id}
                type="button"
                aria-current={item.id === current.id ? "page" : undefined}
                onClick={(event) => {
                  event.currentTarget.scrollIntoView({ block: "nearest", inline: "nearest" });
                  open(item.id);
                }}
                className={cn(
                  "flex min-w-0 cursor-pointer items-center gap-2 rounded-md px-2.5 py-1.5 max-md:shrink-0 max-md:py-2 text-start text-sm transition-colors focus-visible:outline-2 focus-visible:outline-ring",
                  item.id === current.id
                    ? "bg-background font-medium text-foreground shadow-xs"
                    : "text-muted-foreground hover:bg-background/60 hover:text-foreground",
                )}
              >
                {item.icon ? <item.icon className="size-4 shrink-0" aria-hidden="true" /> : <LeoOrb />}
                <span className="min-w-0 truncate">{t(`sections.${item.id}`)}</span>
              </button>
            ))}
          </div>
        </nav>
        <div className="flex min-h-0 min-w-0 flex-1 flex-col">
          <div className="border-b px-4 py-3 pe-12 max-md:sr-only sm:px-6 sm:py-4">
            <h2 className="font-medium text-base sm:text-lg">{t(`sections.${current.id}`)}</h2>
            <DialogDescription className="sr-only">{t("dialog.autosave")}</DialogDescription>
          </div>
          <div data-settings-scroll className="min-h-0 flex-1 overflow-y-auto px-4 py-4 sm:px-6 sm:py-5">
            <SectionBody key={current.id} section={current.id} phoneBar={phoneBar} />
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
