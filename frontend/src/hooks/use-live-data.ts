"use client";

import { useEffect, useRef } from "react";

import { createRefreshRunner } from "@/lib/refresh-runner";
import { onDomainChange } from "@/lib/resource-domains";

/** Как часто экран с живой очередью (заказы, продажи) сверяется с сервером, пока вкладка видна. */
export const LIVE_REFRESH_MS = 5_000;

/** Как часто сверяется список, о переменах в котором сервер сообщает сам (живой поток): опрос — на случай обрыва. */
export const LIVE_FALLBACK_MS = 30_000;

export interface LiveDataOptions {
  /** Сверяться с сервером ещё и с этим периодом, пока вкладка видна; без него — только по поводам. */
  readonly intervalMs?: number;
}

const visible = () => document.visibilityState === "visible";

/**
 * Держит данные экрана свежими без перезагрузки страницы. Экран перечитывает их, когда домены данных изменились
 * извне (в другой вкладке, у другого человека, действием Leo), когда человек вернулся на вкладку и, если задан
 * период, по таймеру, пока вкладка видна. Свою запись экран показывает сам, поэтому она повода не даёт. Чтение
 * должно заменять данные на месте, не сбрасывая фильтры, выбор и открытые окна экрана.
 */
export function useLiveData(domains: readonly string[], refresh: () => unknown, { intervalMs }: LiveDataOptions = {}) {
  const current = useRef(refresh);
  useEffect(() => {
    current.current = refresh;
  }, [refresh]);

  const key = domains.join(" ");
  useEffect(() => {
    const runner = createRefreshRunner(() => current.current());
    const whenVisible = () => {
      if (visible()) runner.run();
    };
    const stops = key
      .split(" ")
      .filter(Boolean)
      .map((domain) =>
        onDomainChange(domain, (origin) => {
          if (origin === "remote") runner.run();
        }),
      );
    window.addEventListener("focus", whenVisible);
    document.addEventListener("visibilitychange", whenVisible);
    const tick = () => {
      if (visible()) runner.tick();
    };
    const timer = intervalMs === undefined ? undefined : window.setInterval(tick, intervalMs);
    return () => {
      runner.stop();
      for (const stop of stops) stop();
      window.removeEventListener("focus", whenVisible);
      document.removeEventListener("visibilitychange", whenVisible);
      window.clearInterval(timer);
    };
  }, [key, intervalMs]);
}
