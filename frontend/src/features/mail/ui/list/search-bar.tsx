"use client";

import { type FormEvent, useState } from "react";

import { Search, X } from "lucide-react";
import { useTranslations } from "use-intl";

import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group";

import { mailRoute, useMailFilters } from "../../model/mail-route";
import { FiltersPopover } from "./filters-popover";

/** Поиск по всей почте; фильтры уточняют его. Вопросы по смыслу — в чате Leo. */
export function SearchBar() {
  const t = useTranslations("mail.search");
  const filters = useMailFilters();
  const [text, setText] = useState(filters.q ?? "");
  const active = Object.values(filters).some((value) => value !== undefined && value !== "");

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    mailRoute.filter({ ...filters, q: text.trim() || undefined });
  };

  return (
    <search>
      <form onSubmit={submit} className="flex items-center gap-2">
        <InputGroup className="flex-1">
          <InputGroupAddon align="inline-start">
            <Search aria-hidden />
          </InputGroupAddon>
          <InputGroupInput
            value={text}
            onChange={(event) => setText(event.currentTarget.value)}
            placeholder={t("placeholder")}
            aria-label={t("placeholder")}
            dir="auto"
            type="search"
            enterKeyHint="search"
          />
          <InputGroupAddon align="inline-end" className="gap-0.5">
            {active ? (
              <InputGroupButton
                variant="ghost"
                size="icon-xs"
                aria-label={t("clear")}
                onClick={() => {
                  setText("");
                  mailRoute.filter({});
                }}
              >
                <X />
              </InputGroupButton>
            ) : null}
            <FiltersPopover />
          </InputGroupAddon>
        </InputGroup>
      </form>
    </search>
  );
}
