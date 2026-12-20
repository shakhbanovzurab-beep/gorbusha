"use client";

import { SlidersHorizontal } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldGroup } from "@/components/ui/field";
import { FieldLabel } from "@/components/ui/field-text";
import { Input } from "@/components/ui/input";
import { InputGroupButton } from "@/components/ui/input-group";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import type { MailFilters } from "../../domain/types";
import { mailRoute, useMailFilters } from "../../model/mail-route";

const day = (value: FormDataEntryValue | null) => (value ? new Date(`${value}T00:00:00`).toISOString() : undefined);
const text = (value: FormDataEntryValue | null) => String(value ?? "").trim() || undefined;

/** Расширенный поиск: отправитель, получатель, тема, даты, вложения, непрочитанные, важные — вместе. */
export function FiltersPopover() {
  const t = useTranslations("mail.search");
  const filters = useMailFilters();

  const apply = (data: FormData) => {
    const next: MailFilters = {
      q: filters.q,
      sender: text(data.get("sender")),
      recipient: text(data.get("recipient")),
      subject: text(data.get("subject")),
      after: day(data.get("after")),
      before: day(data.get("before")),
      has_attachments: data.get("attachments") ? true : undefined,
      unread: data.get("unread") ? true : undefined,
      important: data.get("important") ? true : undefined,
    };
    mailRoute.filter(next);
  };

  return (
    <Popover>
      <PopoverTrigger asChild>
        <InputGroupButton variant="ghost" size="icon-xs" aria-label={t("filters")} title={t("filters")}>
          <SlidersHorizontal />
        </InputGroupButton>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[min(20rem,calc(100vw-2rem))]">
        <form action={apply} className="flex flex-col gap-3">
          <FieldGroup className="gap-3">
            {(["sender", "recipient", "subject"] as const).map((name) => (
              <Field key={name}>
                <FieldLabel htmlFor={`mail-filter-${name}`}>{t(name)}</FieldLabel>
                <Input id={`mail-filter-${name}`} name={name} defaultValue={filters[name] ?? ""} dir="auto" />
              </Field>
            ))}
            <div className="grid grid-cols-2 gap-2">
              <Field>
                <FieldLabel htmlFor="mail-filter-after">{t("after")}</FieldLabel>
                <Input id="mail-filter-after" name="after" type="date" defaultValue={filters.after?.slice(0, 10)} />
              </Field>
              <Field>
                <FieldLabel htmlFor="mail-filter-before">{t("before")}</FieldLabel>
                <Input id="mail-filter-before" name="before" type="date" defaultValue={filters.before?.slice(0, 10)} />
              </Field>
            </div>
            {(["attachments", "unread", "important"] as const).map((name) => (
              <Field key={name} orientation="horizontal">
                <Checkbox
                  id={`mail-filter-${name}`}
                  name={name}
                  defaultChecked={Boolean(name === "attachments" ? filters.has_attachments : filters[name])}
                />
                <FieldLabel htmlFor={`mail-filter-${name}`} className="font-normal">
                  {t(name)}
                </FieldLabel>
              </Field>
            ))}
          </FieldGroup>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" size="sm" onClick={() => mailRoute.filter({})}>
              {t("reset")}
            </Button>
            <Button type="submit" size="sm">
              {t("apply")}
            </Button>
          </div>
        </form>
      </PopoverContent>
    </Popover>
  );
}
