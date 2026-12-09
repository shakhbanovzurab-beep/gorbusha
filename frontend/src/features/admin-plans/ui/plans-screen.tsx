"use client";

import { PlansTab } from "./plans-tab";

export function PlansScreen() {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-3xl tracking-tight">Тарифы</h1>
      <PlansTab />
    </div>
  );
}
