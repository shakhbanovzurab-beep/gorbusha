"use client";

import { EyeOff } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { useAppearance } from "@/features/preferences/model/use-appearance";

import { useOpenSettings } from "../../model/dialog-store";

/**
 * Компактный знак в шапке: режим стримера включён. Не перекрывает рабочую область и не мигает. Нажатие
 * открывает настройки внешнего вида — выключить режим одним случайным щелчком по знаку нельзя.
 */
export function StreamerBadge() {
  const t = useTranslations("settingsAppearance");
  const on = useAppearance((state) => state.appearance.streamer_mode);
  const openSettings = useOpenSettings();
  if (!on) return null;

  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      className="gap-1.5 text-xs"
      title={t("streamer.badgeHint")}
      onClick={() => openSettings("appearance")}
    >
      <EyeOff data-icon="inline-start" aria-hidden="true" />
      <span className="hidden sm:inline">{t("streamer.badge")}</span>
      <span className="sr-only sm:hidden">{t("streamer.badge")}</span>
    </Button>
  );
}
