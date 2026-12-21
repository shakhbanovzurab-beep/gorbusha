"use client";

import { Settings } from "lucide-react";
import { useTranslations } from "use-intl";
import { useShallow } from "zustand/react/shallow";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import { APPEARANCE_DEFAULTS } from "../domain/appearance";
import { updateAppearance } from "../model/appearance-actions";
import { usePreferencesStore } from "../model/preferences-provider";
import { useAppearance } from "../model/use-appearance";
import { PreferenceToggle } from "./preference-toggle";

/** The header's layout settings, in the interface language (Russian in the admin panel). */
export function LayoutControls() {
  const t = useTranslations("layoutControls");
  // Тема — часть внешнего вида на сервере; остальное здесь — раскладка этого браузера.
  const themeMode = useAppearance((state) => state.appearance.theme_mode);
  const { values, setPreference, resetPreferences } = usePreferencesStore(
    useShallow((state) => ({
      values: state.values,
      setPreference: state.setPreference,
      resetPreferences: state.resetPreferences,
    })),
  );

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={t("layoutSettings")}>
          <Settings className="size-5" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end">
        <div className="flex flex-col gap-5">
          <div className="space-y-1.5">
            <h4 className="font-medium text-sm leading-none">{t("preferences")}</h4>
            <p className="text-muted-foreground text-xs">{t("preferencesHint")}</p>
          </div>
          <div className="space-y-3 **:data-[slot=toggle-group]:w-full **:data-[slot=toggle-group-item]:flex-1 **:data-[slot=toggle-group-item]:text-xs">
            <PreferenceToggle
              label={t("themeMode")}
              value={themeMode}
              onChange={(mode) => void updateAppearance({ theme_mode: mode })}
              options={[
                { value: "light", label: t("light") },
                { value: "dark", label: t("dark") },
                { value: "system", label: t("system") },
              ]}
            />
            <PreferenceToggle
              label={t("pageLayout")}
              value={values.content_layout}
              onChange={(layout) => setPreference("content_layout", layout)}
              options={[
                { value: "centered", label: t("centered") },
                { value: "full-width", label: t("fullWidth") },
              ]}
            />
            <PreferenceToggle
              label={t("navbarBehavior")}
              value={values.navbar_style}
              onChange={(style) => setPreference("navbar_style", style)}
              options={[
                { value: "sticky", label: t("sticky") },
                { value: "scroll", label: t("scroll") },
              ]}
            />
            <PreferenceToggle
              label={t("sidebarStyle")}
              value={values.sidebar_variant}
              onChange={(variant) => setPreference("sidebar_variant", variant)}
              options={[
                { value: "inset", label: t("inset") },
                { value: "sidebar", label: t("sidebar") },
                { value: "floating", label: t("floating") },
              ]}
            />
            <PreferenceToggle
              label={t("collapseMode")}
              value={values.sidebar_collapsible}
              onChange={(mode) => setPreference("sidebar_collapsible", mode)}
              options={[
                { value: "icon", label: t("icon") },
                { value: "offcanvas", label: t("offcanvas") },
              ]}
            />

            <Button
              type="button"
              size="sm"
              variant="outline"
              className="w-full text-xs"
              onClick={() => {
                resetPreferences();
                void updateAppearance({ theme_mode: APPEARANCE_DEFAULTS.theme_mode });
              }}
            >
              {t("restore")}
            </Button>
          </div>
        </div>
      </PopoverContent>
    </Popover>
  );
}
