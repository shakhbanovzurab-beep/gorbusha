"use client";

import { useDeferredValue, useState } from "react";

import { Search, Users } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";

import type { ContactOrder } from "../../domain/types";
import { useContacts } from "../../model/side-queries";
import { ContactRow } from "./contact-row";
import { SidePanel } from "./side-panel";

const ORDERS: readonly ContactOrder[] = ["recent", "name"];

/** Все, с кем аккаунт переписывался: поиск по имени и адресу, недавние или по имени. */
export function ContactsPanel() {
  const t = useTranslations("mailPanels.contacts");
  const format = useFormatter();
  const [query, setQuery] = useState("");
  const [order, setOrder] = useState<ContactOrder>("recent");
  const deferred = useDeferredValue(query.trim());
  const contacts = useContacts(deferred, order);
  const items = contacts.data ?? [];

  return (
    <SidePanel title={t("title")}>
      <div className="flex flex-col gap-2 border-b px-4 pb-3">
        <InputGroup>
          <InputGroupAddon align="inline-start">
            <Search aria-hidden />
          </InputGroupAddon>
          <InputGroupInput
            type="search"
            value={query}
            onChange={(event) => setQuery(event.currentTarget.value)}
            placeholder={t("search")}
            aria-label={t("search")}
            dir="auto"
          />
        </InputGroup>
        <div className="flex items-center justify-between gap-2 text-sm">
          <span className="text-muted-foreground tabular-nums" aria-live="polite">
            {contacts.isSuccess ? t("total", { count: items.length, shown: format.number(items.length) }) : null}
          </span>
          <Select value={order} onValueChange={(value) => setOrder(value as ContactOrder)}>
            <SelectTrigger size="sm" className="border-0 text-primary shadow-none" aria-label={t("orderLabel")}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent align="end">
              <SelectGroup>
                {ORDERS.map((item) => (
                  <SelectItem key={item} value={item}>
                    {t(`order.${item}`)}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-2">
        {contacts.isPending ? <ContactsSkeleton /> : null}
        {contacts.isError ? <p className="p-3 text-destructive text-sm">{t("error")}</p> : null}
        {contacts.isSuccess && items.length === 0 ? (
          <Empty className="border-0">
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <Users />
              </EmptyMedia>
              <EmptyTitle>{deferred ? t("nothing") : t("emptyTitle")}</EmptyTitle>
              {deferred ? null : <EmptyDescription>{t("empty")}</EmptyDescription>}
            </EmptyHeader>
          </Empty>
        ) : null}
        <ul className="flex flex-col">
          {items.map((contact) => (
            <ContactRow key={contact.address} contact={contact} />
          ))}
        </ul>
      </div>
    </SidePanel>
  );
}

function ContactsSkeleton() {
  return (
    <div className="flex flex-col gap-3 p-2" aria-busy="true">
      {[0, 1, 2, 3].map((item) => (
        <div key={item} className="flex items-center gap-3">
          <Skeleton className="size-10 rounded-full" />
          <div className="flex flex-1 flex-col gap-1.5">
            <Skeleton className="h-4 w-1/2" />
            <Skeleton className="h-3 w-3/4" />
          </div>
        </div>
      ))}
    </div>
  );
}
