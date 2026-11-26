"use client";

import { createContext, type ReactNode, use, useEffect, useState } from "react";

type Recharts = typeof import("recharts");

const RechartsContext = createContext<Recharts | null>(null);

async function loadRecharts(): Promise<Recharts> {
  return import("recharts");
}

/** Загружает recharts после открытия аналитики, а не вместе с основным бандлом. */
export function RechartsProvider({ children }: { children: ReactNode }) {
  const [recharts, setRecharts] = useState<Recharts | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    void loadRecharts()
      .then((module) => {
        if (alive) setRecharts(module);
      })
      .catch(() => {
        if (alive) setFailed(true);
      });
    return () => {
      alive = false;
    };
  }, []);

  if (failed) {
    return (
      <div
        className="flex h-64 items-center justify-center rounded-xl border bg-card text-muted-foreground text-sm"
        role="alert"
      >
        Не удалось загрузить графики
      </div>
    );
  }

  if (recharts === null) {
    return (
      <div
        className="flex h-64 items-center justify-center rounded-xl border bg-card text-muted-foreground text-sm"
        role="status"
      >
        Загружаются графики…
      </div>
    );
  }

  return <RechartsContext value={recharts}>{children}</RechartsContext>;
}

/** Компоненты recharts из ближайшего провайдера. */
export function useRecharts(): Recharts {
  const recharts = use(RechartsContext);
  if (recharts === null) throw new Error("useRecharts используется вне RechartsProvider");
  return recharts;
}
