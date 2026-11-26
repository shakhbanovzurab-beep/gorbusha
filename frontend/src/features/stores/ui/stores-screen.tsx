"use client";

import { Store } from "lucide-react";

import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";

/**
 * The registered shops — the platform's clients. The marketplace API does not expose a
 * store directory yet, so the honest state is empty: no seeded shops stand in for real ones.
 */
export function StoresScreen() {
  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Магазины</h1>
      <Empty className="rounded-xl border bg-card py-16">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <Store aria-hidden="true" />
          </EmptyMedia>
          <EmptyTitle>Магазинов пока нет</EmptyTitle>
          <EmptyDescription>
            Здесь появятся магазины, зарегистрированные на платформе.
          </EmptyDescription>
        </EmptyHeader>
      </Empty>
    </div>
  );
}
