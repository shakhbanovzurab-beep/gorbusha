"use client";

import { cn } from "cn";
import { Palette } from "lucide-react";
import { useTranslations } from "use-intl";

import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  ACCENT_VALUES,
  type Accent,
  type ThemeLook,
  type ThemeLookPatch,
} from "@/features/preferences/domain/appearance";
import { fontOptions } from "@/features/preferences/domain/fonts";
import { THEME_PRESET_VALUES, type ThemePreset } from "@/lib/preferences/theme";

import { SettingsRow } from "../settings-row";
import { SegmentedChoice } from "./segmented-choice";

/** Ключ подписи палитры в каталоге: ключи сообщений — camelCase. */
const PALETTE_KEYS = {
  default: "default",
  brutalist: "brutalist",
  "soft-pop": "softPop",
  tangerine: "tangerine",
} as const satisfies Record<ThemePreset, string>;

/** Образец акцента: именованный цвет Tailwind, в тёмной теме — светлее, как и сам акцент. */
const ACCENT_SWATCH: Record<Exclude<Accent, "palette">, string> = {
  blue: "bg-blue-600 dark:bg-blue-400",
  violet: "bg-violet-600 dark:bg-violet-400",
  green: "bg-green-700 dark:bg-green-400",
  orange: "bg-orange-700 dark:bg-orange-400",
  rose: "bg-rose-600 dark:bg-rose-400",
};

function AccentMark({ accent, label }: { accent: Accent; label: string }) {
  return (
    <>
      {accent === "palette" ? (
        <Palette aria-hidden="true" />
      ) : (
        <span aria-hidden="true" className={cn("size-3.5 rounded-full", ACCENT_SWATCH[accent])} />
      )}
      <span className="sr-only">{label}</span>
    </>
  );
}

/** Палитра, акцент и шрифт одной темы (или общие для обеих, пока темы не разделены). */
export function ThemeLookFields({
  scope,
  look,
  onChange,
}: {
  scope: "light" | "dark";
  look: ThemeLook;
  onChange: (patch: ThemeLookPatch) => void;
}) {
  const t = useTranslations("settingsAppearance");
  const fontId = `appearance-${scope}-font`;

  return (
    <>
      <SettingsRow title={t("look.palette.title")} description={t("look.palette.description")}>
        <SegmentedChoice
          label={t("look.palette.title")}
          value={look.palette}
          options={THEME_PRESET_VALUES.map((value) => ({
            value,
            label: t(`look.palette.options.${PALETTE_KEYS[value]}`),
          }))}
          onChange={(palette) => onChange({ palette })}
        />
      </SettingsRow>
      <SettingsRow title={t("look.accent.title")} description={t("look.accent.description")}>
        <SegmentedChoice
          label={t("look.accent.title")}
          value={look.accent}
          options={ACCENT_VALUES.map((value) => {
            const name = t(`look.accent.options.${value}`);
            return { value, title: name, label: <AccentMark accent={value} label={name} /> };
          })}
          onChange={(accent) => onChange({ accent })}
        />
      </SettingsRow>
      <SettingsRow title={t("look.font.title")} description={t("look.font.description")} htmlFor={fontId}>
        <Select
          value={look.font}
          onValueChange={(font) => {
            const option = fontOptions.find((item) => item.key === font);
            if (option) onChange({ font: option.key });
          }}
        >
          <SelectTrigger id={fontId} className="w-48">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {fontOptions.map((option) => (
                <SelectItem key={option.key} value={option.key}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </SettingsRow>
    </>
  );
}
