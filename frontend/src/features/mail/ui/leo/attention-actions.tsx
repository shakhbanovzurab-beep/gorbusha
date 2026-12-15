"use client";

import { Check, Clock, EyeOff, Star, Undo2 } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu-items";

import { snoozeOptions } from "../../domain/snooze";
import type { MailReading } from "../../domain/types";
import { useLeoMail } from "../../model/use-leo-mail";

/** Решения человека по письму: сделано, отложить, не важно — или «важно», если Leo ошибся. Leo учится на них. */
export function AttentionActions({ reading }: { reading: MailReading }) {
  const t = useTranslations("mailAssist.leo");
  const { attention } = useLeoMail();
  const act = (action: "done" | "undo" | "snooze" | "dismiss" | "confirm", until?: Date) =>
    attention.mutate({ id: reading.message_id, action, until: until?.toISOString() });
  const busy = attention.isPending;

  if (reading.done_at || (reading.snoozed_until && new Date(reading.snoozed_until) > new Date()))
    return (
      <div className="flex items-center gap-2 text-muted-foreground text-xs">
        <span>{reading.done_at ? t("doneNote") : t("snoozedNote")}</span>
        <Button size="xs" variant="ghost" disabled={busy} onClick={() => act("undo")}>
          <Undo2 data-icon="inline-start" />
          {t("undo")}
        </Button>
      </div>
    );

  if (reading.triage !== "needs_you")
    return (
      <div className="flex">
        <Button size="xs" variant="ghost" disabled={busy} onClick={() => act("confirm")}>
          <Star data-icon="inline-start" />
          {t("confirm")}
        </Button>
      </div>
    );

  return (
    <div className="flex flex-wrap gap-1.5">
      <Button size="xs" disabled={busy} onClick={() => act("done")}>
        <Check data-icon="inline-start" />
        {t("done")}
      </Button>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button size="xs" variant="outline" disabled={busy}>
            <Clock data-icon="inline-start" />
            {t("snooze")}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuGroup>
            {snoozeOptions().map((option) => (
              <DropdownMenuItem key={option.key} onSelect={() => act("snooze", option.until)}>
                {t(`snoozeUntil.${option.key}`)}
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
        </DropdownMenuContent>
      </DropdownMenu>
      <Button size="xs" variant="ghost" disabled={busy} onClick={() => act("dismiss")}>
        <EyeOff data-icon="inline-start" />
        {t("dismiss")}
      </Button>
    </div>
  );
}
