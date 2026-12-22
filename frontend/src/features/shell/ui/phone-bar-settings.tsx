"use client";

import { cn } from "cn";
import { Plus } from "lucide-react";
import { useTranslations } from "use-intl";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  DropdownMenuItem,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu-items";
import { placeSection, tabsOf, tabsPatch } from "@/features/preferences/domain/phone-tabs";
import { updateAppearance } from "@/features/preferences/model/appearance-actions";
import { useAppearance } from "@/features/preferences/model/use-appearance";
import { SettingsGroup } from "@/features/settings/ui/settings-row";
import type { Panel } from "@/lib/panel";

import { type NavGroup, type NavMainLinkItem, sectionOf } from "./navigation";
import { linksOf, usePhoneTabs } from "./panel-navigation";
import { phoneTabClass } from "./phone-tab-class";

/** Места нижней панели по порядку: столько же, сколько хранит сервер (`PHONE_TABS_MAX`). */
const SLOTS = [0, 1, 2, 3, 4] as const;

/** Одно место панели: нажатие открывает список разделов. На свободное место встаёт раздел, которого на ней нет. */
function BarSlot({
  slot,
  link,
  choices,
  onChoose,
  onRemove,
}: {
  slot: number;
  link: NavMainLinkItem | undefined;
  choices: readonly NavMainLinkItem[];
  onChoose: (section: string) => void;
  /** Нет — раздел последний на панели, и убрать его нельзя. */
  onRemove: (() => void) | undefined;
}) {
  const t = useTranslations("settingsAppearance.phoneBar");
  const Icon = link?.icon ?? Plus;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label={link ? t("slot", { position: slot + 1, section: link.title }) : undefined}
        disabled={choices.length === 0}
        className={cn(
          phoneTabClass,
          "cursor-pointer rounded-lg hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-default disabled:opacity-50 data-[state=open]:bg-muted",
          link ? "text-foreground" : "text-muted-foreground",
        )}
      >
        <Icon strokeWidth={1.75} aria-hidden="true" />
        <span className="max-w-full truncate">{link?.title ?? t("add")}</span>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="center" className="w-56">
        <DropdownMenuRadioGroup value={link ? sectionOf(link.url) : ""} onValueChange={onChoose}>
          {choices.map((choice) => (
            <DropdownMenuRadioItem key={choice.id} value={sectionOf(choice.url)}>
              {choice.icon ? <choice.icon aria-hidden="true" /> : null}
              {choice.title}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
        {link && onRemove ? (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuGroup>
              <DropdownMenuItem onSelect={onRemove}>{t("remove")}</DropdownMenuItem>
            </DropdownMenuGroup>
          </>
        ) : null}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/**
 * Settings › Appearance: образец нижней панели телефона, который правят на месте. Панель каждого кабинета своя;
 * выбор хранится с остальным внешним видом, поэтому настроить телефон можно и с компьютера.
 */
export function PhoneBarSettings({ panel, groups }: { panel: Panel; groups: readonly NavGroup[] }) {
  const t = useTranslations("settingsAppearance.phoneBar");
  const saved = useAppearance((state) => tabsOf(state.appearance.phone_tabs, panel));
  const tabs = usePhoneTabs(groups, panel);
  const links = linksOf(groups);
  const shown = tabs.map((tab) => sectionOf(tab.url));
  const taken = new Set(shown);
  const free = links.filter((link) => !taken.has(sectionOf(link.url)));
  const save = (sections: readonly string[]) => void updateAppearance({ phone_tabs: tabsPatch(panel, sections) });

  return (
    <SettingsGroup>
      <div className="flex flex-col gap-3 py-4">
        <div className="flex flex-col gap-1">
          <p className="font-medium text-sm">{t("title")}</p>
          <p className="text-muted-foreground text-sm">{t("description")}</p>
        </div>
        <fieldset
          aria-label={t("title")}
          data-slot="phone-bar-settings"
          className="grid w-full max-w-sm auto-cols-auto grid-flow-col rounded-xl border bg-background p-1"
        >
          {SLOTS.map((slot) => {
            const link = tabs[slot];
            return (
              <BarSlot
                key={slot}
                slot={slot}
                link={link}
                choices={link ? links : free}
                onChoose={(section) => save(placeSection(saved, shown, slot, section))}
                onRemove={
                  link && tabs.length > 1 ? () => save(saved.filter((item) => item !== shown[slot])) : undefined
                }
              />
            );
          })}
        </fieldset>
      </div>
    </SettingsGroup>
  );
}
