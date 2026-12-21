"use client";

import type { ReactNode } from "react";

import { useTranslations } from "use-intl";

import { useStreamerMode } from "../model/use-appearance";

/**
 * Значение, которое режим стримера размывает целиком (сумма, остаток, номер): CSS по `data-sensitive`. Пока
 * режим активен, вспомогательные технологии слышат «Скрытое значение», а не само число — озвучка экрана тоже
 * попадает в трансляцию. Числа без этой обёртки размываются глобально, по тексту страницы.
 */
export function SensitiveValue({ children, className }: { children: ReactNode; className?: string }) {
  const masked = useStreamerMode();
  const t = useTranslations("settingsAppearance");
  return (
    <span data-sensitive="" className={className}>
      <span aria-hidden={masked || undefined}>{children}</span>
      {masked ? <span className="sr-only">{t("streamer.hiddenValue")}</span> : null}
    </span>
  );
}

/**
 * Визуализация данных, которую режим стримера размывает вся, с подписями, легендой и подсказками внутри.
 * Графики на `ChartContainer` размываются и без неё (`data-slot="chart"`); обёртка — для своих SVG и canvas.
 * Структура не меняется при смене режима, поэтому график не пересоздаётся.
 */
export function SensitiveChart({ children, className }: { children: ReactNode; className?: string }) {
  const masked = useStreamerMode();
  return (
    <div data-sensitive-chart="" aria-hidden={masked || undefined} className={className}>
      {children}
    </div>
  );
}
