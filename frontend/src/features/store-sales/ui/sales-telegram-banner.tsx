"use client";

import { Send } from "lucide-react";

import { Button } from "@/components/ui/button";
import { compactMoney, integer } from "@/features/store-portal/domain/format";

/** The banner about the store's Telegram bot sales in the selected period. */
export function SalesTelegramBanner({
  totals,
  botUsername,
  onConfigure,
}: {
  totals: { telegramCount: number; telegramRevenue: number };
  botUsername: string | undefined;
  onConfigure: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card px-4 py-3">
      <div className="flex items-start gap-3">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-muted">
          <Send className="size-4" aria-hidden="true" />
        </span>
        <div className="flex flex-col gap-0.5">
          <p className="font-medium text-sm">Продажи из Telegram</p>
          <p className="text-muted-foreground text-sm">
            {botUsername ? `@${botUsername}` : "Telegram-бот"} принёс {integer(totals.telegramCount)} продаж на{" "}
            {compactMoney(totals.telegramRevenue)} за выбранный период.
          </p>
        </div>
      </div>
      <Button type="button" variant="outline" size="sm" onClick={onConfigure}>
        Настроить бота
      </Button>
    </div>
  );
}
