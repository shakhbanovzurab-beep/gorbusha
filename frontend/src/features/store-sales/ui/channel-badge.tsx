import { cn } from "cn";
import { Globe, PenLine, Plug, Send, Store } from "lucide-react";

import type { SaleChannel } from "../domain/sale";
import { SALE_CHANNEL_LABELS } from "../domain/sale";

const CHANNEL = {
  telegram: {
    icon: Send,
    className: "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-400",
  },
  site: {
    icon: Globe,
    className:
      "border-violet-200 bg-violet-50 text-violet-700 dark:border-violet-900 dark:bg-violet-950 dark:text-violet-400",
  },
  retail: {
    icon: Store,
    className:
      "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-400",
  },
  api: { icon: Plug, className: "border-border bg-muted/50 text-muted-foreground" },
  manual: {
    icon: PenLine,
    className:
      "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-400",
  },
} as const;

/** Канал продажи: Telegram-бот, сайт, розница или внешний сервис. */
export function ChannelBadge({
  channel,
  botUsername,
  className,
}: {
  channel: SaleChannel;
  botUsername?: string;
  className?: string;
}) {
  const { icon: Icon, className: tone } = CHANNEL[channel];
  return (
    <span
      className={cn("inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-xs", tone, className)}
      title={botUsername ? `@${botUsername}` : undefined}
    >
      <Icon className="size-3" aria-hidden="true" />
      {SALE_CHANNEL_LABELS[channel]}
    </span>
  );
}
