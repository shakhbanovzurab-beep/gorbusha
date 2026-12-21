"use client";

import { useEffect } from "react";

import { RotateCcw } from "lucide-react";
import { useTranslations } from "use-intl";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  CODE_FONT,
  DIFF_MARKER_VALUES,
  INTERFACE_FONT,
  REDUCED_MOTION_VALUES,
  type ThemeLookPatch,
} from "@/features/preferences/domain/appearance";
import { restoreAppearanceDefaults, updateAppearance } from "@/features/preferences/model/appearance-actions";
import { preloadProtection } from "@/features/preferences/model/streamer-protection-loader";
import { useAppearance } from "@/features/preferences/model/use-appearance";
import { THEME_MODE_VALUES } from "@/lib/preferences/theme";

import { SettingSwitch } from "../setting-switch";
import { SettingsGroup, SettingsRow } from "../settings-row";
import { FontSizeField } from "./font-size-field";
import { SegmentedChoice } from "./segmented-choice";
import { ThemeLookFields } from "./theme-look-fields";

const save = (patch: Parameters<typeof updateAppearance>[0]) => void updateAppearance(patch);

/**
 * Settings › Appearance: одни настройки на обе панели и все устройства. Каждое изменение видно сразу и
 * сохраняется само; сбой сохранения возвращает последнее сохранённое и говорит об этом здесь же.
 */
export function AppearanceSection() {
  const t = useTranslations("settingsAppearance");
  const appearance = useAppearance((state) => state.appearance);
  const saveFailed = useAppearance((state) => state.saveFailed);
  useEffect(preloadProtection, []);
  const look = (scope: "light" | "dark") => (patch: ThemeLookPatch) =>
    save(scope === "light" ? { light: patch } : { dark: patch });

  return (
    <div data-appearance-section="" className="flex flex-col gap-6">
      <SettingsGroup>
        <SettingsRow
          title={t("interfaceFont.title")}
          description={t("interfaceFont.description")}
          htmlFor="appearance-interface-font"
        >
          <FontSizeField
            id="appearance-interface-font"
            value={appearance.interface_font_size}
            bounds={INTERFACE_FONT}
            onChange={(size) => save({ interface_font_size: size })}
          />
        </SettingsRow>
        <SettingsRow title={t("codeFont.title")} description={t("codeFont.description")} htmlFor="appearance-code-font">
          <FontSizeField
            id="appearance-code-font"
            value={appearance.code_font_size}
            bounds={CODE_FONT}
            onChange={(size) => save({ code_font_size: size })}
          />
        </SettingsRow>
      </SettingsGroup>

      <SettingsGroup>
        <SettingsRow title={t("reducedMotion.title")} description={t("reducedMotion.description")}>
          <SegmentedChoice
            label={t("reducedMotion.title")}
            value={appearance.reduced_motion}
            options={REDUCED_MOTION_VALUES.map((value) => ({ value, label: t(`reducedMotion.options.${value}`) }))}
            onChange={(reduced_motion) => save({ reduced_motion })}
          />
        </SettingsRow>
        <SettingsRow title={t("theme.title")} description={t("theme.description")}>
          <SegmentedChoice
            label={t("theme.title")}
            value={appearance.theme_mode}
            options={THEME_MODE_VALUES.map((value) => ({ value, label: t(`theme.options.${value}`) }))}
            onChange={(theme_mode) => save({ theme_mode })}
          />
        </SettingsRow>
        <SettingSwitch
          id="appearance-separate-themes"
          checked={appearance.separate_themes}
          onCheckedChange={(separate_themes) => save({ separate_themes })}
          title={t("separateThemes.title")}
          description={t("separateThemes.description")}
        />
      </SettingsGroup>

      {appearance.separate_themes ? (
        <>
          <SettingsGroup title={t("look.light")}>
            <ThemeLookFields scope="light" look={appearance.light} onChange={look("light")} />
          </SettingsGroup>
          <SettingsGroup title={t("look.dark")}>
            <ThemeLookFields scope="dark" look={appearance.dark} onChange={look("dark")} />
          </SettingsGroup>
        </>
      ) : (
        <SettingsGroup title={t("look.shared")}>
          <ThemeLookFields scope="light" look={appearance.light} onChange={look("light")} />
        </SettingsGroup>
      )}

      <SettingsGroup>
        <SettingSwitch
          id="appearance-streamer-mode"
          checked={appearance.streamer_mode}
          onCheckedChange={(streamer_mode) => save({ streamer_mode })}
          title={t("streamer.title")}
          description={t("streamer.description")}
        />
        <SettingsRow title={t("diffMarkers.title")} description={t("diffMarkers.description")}>
          <SegmentedChoice
            label={t("diffMarkers.title")}
            value={appearance.diff_markers}
            options={DIFF_MARKER_VALUES.map((value) => ({ value, label: t(`diffMarkers.options.${value}`) }))}
            onChange={(diff_markers) => save({ diff_markers })}
          />
        </SettingsRow>
      </SettingsGroup>

      {saveFailed ? (
        <Alert variant="destructive" aria-live="polite">
          <AlertDescription>{t("saveFailed")}</AlertDescription>
        </Alert>
      ) : null}
      <div className="flex justify-end border-t pt-4">
        <Button type="button" variant="outline" size="sm" onClick={() => void restoreAppearanceDefaults()}>
          <RotateCcw data-icon="inline-start" aria-hidden="true" />
          {t("restore")}
        </Button>
      </div>
    </div>
  );
}
