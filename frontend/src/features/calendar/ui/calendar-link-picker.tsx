"use client";

import { useState } from "react";

import { Check, ChevronDown, Link2, Video } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import { useCalendarLinkOptions } from "../model/use-calendar-link-options";

const DATE = /^\d{4}-\d{2}-\d{2}T/;

/** A searchable list of platform objects instead of a raw id. */
export function CalendarLinkPicker({
  type,
  value,
  title,
  onSelect,
}: {
  type: string;
  value: string | null;
  title: string | null;
  onSelect: (id: string, title: string) => void;
}) {
  const t = useTranslations("calendar");
  const common = useTranslations("common");
  const format = useFormatter();
  const [open, setOpen] = useState(false);
  const options = useCalendarLinkOptions(type);
  const selected = options.data?.find((item) => item.id === value);
  const label = selected?.title || title || t(`form.link_${type}` as "form.link_event");
  const hint = (subtitle: string | null) => {
    if (!subtitle) return null;
    if (!DATE.test(subtitle)) return subtitle;
    return format.dateTime(new Date(subtitle), { dateStyle: "medium", timeStyle: "short" });
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button type="button" variant="outline" className="w-full justify-between font-normal">
          <span className="flex min-w-0 items-center gap-2">
            <Link2 className="size-4 shrink-0" />
            <span className="truncate" dir="auto">
              {label}
            </span>
          </span>
          <ChevronDown className="size-4 shrink-0 opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[--radix-popover-trigger-width] min-w-0 p-0">
        <Command>
          <CommandInput placeholder={t("form.searchLink")} />
          <CommandList>
            <CommandEmpty>{options.isLoading ? common("feedback.loading") : t("form.noLinkOptions")}</CommandEmpty>
            <CommandGroup>
              {(options.data ?? []).map((item) => (
                <CommandItem
                  key={item.id}
                  value={`${item.title} ${item.id}`}
                  onSelect={() => {
                    setOpen(false);
                    onSelect(item.id, item.title);
                  }}
                  className="flex-col items-start gap-0.5"
                >
                  <span className="flex w-full items-center gap-2">
                    <span className="min-w-0 flex-1 truncate font-medium" dir="auto">
                      {item.title}
                    </span>
                    {item.id === value ? <Check className="size-4" /> : null}
                  </span>
                  {hint(item.subtitle) ? (
                    <span className="text-muted-foreground text-xs">{hint(item.subtitle)}</span>
                  ) : null}
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}

/** A room has no list: saving opens one, or keeps the one already linked. */
export function NewRoomNote({ existing = false }: { existing?: boolean }) {
  const t = useTranslations("calendar");
  return (
    <div className="flex items-start gap-2 rounded-lg border bg-muted/30 p-3 text-sm">
      <Video className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
      <p className="text-muted-foreground">{t(existing ? "form.roomExisting" : "form.roomOnSave")}</p>
    </div>
  );
}
