"use client";

import { MapPin, MessageSquare, Phone, Send, User } from "lucide-react";

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { ComplaintButton } from "@/features/complaints/ui/complaint-button";
import { Link } from "@/lib/navigation";

import type { StoreDirectoryItem } from "../domain/directory";
import { date, initials } from "./format";
import { StoreStatusBadge } from "./status-badge";

/** Карточка магазина справа: публичные поля справочника и быстрый звонок. */
export function StoreDirectorySheet({
  store,
  onOpenChange,
}: {
  store: StoreDirectoryItem | null;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Sheet open={store !== null} onOpenChange={onOpenChange}>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-md">
        {store ? (
          <>
            <SheetHeader className="gap-3 border-b p-5">
              <div className="flex items-center gap-3">
                <Avatar className="size-11 rounded-xl">
                  {store.avatar_url ? (
                    <AvatarImage src={store.avatar_url} alt="" className="rounded-xl object-cover" />
                  ) : null}
                  <AvatarFallback className="rounded-xl font-medium text-muted-foreground text-sm">
                    {initials(store.name)}
                  </AvatarFallback>
                </Avatar>
                <div className="min-w-0">
                  <SheetTitle className="truncate">{store.name}</SheetTitle>
                  <SheetDescription className="truncate">{store.city || "Город не указан"}</SheetDescription>
                </div>
              </div>
              <StoreStatusBadge status={store.status} className="w-fit" />
            </SheetHeader>

            <div className="flex flex-col gap-6 p-5">
              <section className="flex flex-col gap-2">
                <h3 className="font-medium text-sm">О магазине</h3>
                <p className="whitespace-pre-wrap text-muted-foreground text-sm">
                  {store.profile || "Профиль не заполнен."}
                </p>
              </section>

              <section className="flex flex-col gap-3">
                <h3 className="font-medium text-sm">Контакты</h3>
                <Contact icon={MapPin} value={store.address || store.city || "Адрес не указан"} />
                <Contact icon={User} value={store.contact_name || "Контактное лицо не указано"} />
                <Contact
                  icon={Phone}
                  value={store.phone || "Телефон не указан"}
                  href={store.phone ? `tel:${store.phone.replace(/[^\d+]/g, "")}` : undefined}
                />
                {store.telegram_username ? (
                  <Contact
                    icon={Send}
                    value={`@${store.telegram_username.replace(/^@/, "")}`}
                    href={`https://t.me/${encodeURIComponent(store.telegram_username.replace(/^@/, ""))}`}
                    external
                  />
                ) : (
                  <Contact icon={Send} value="Telegram не указан" />
                )}
              </section>

              <section className="flex flex-col gap-2 rounded-lg border bg-muted/30 p-4">
                <div className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-muted-foreground">Статус</span>
                  <StoreStatusBadge status={store.status} />
                </div>
                <div className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-muted-foreground">Регистрация</span>
                  <span className="font-medium">{store.registered_at ? date(store.registered_at) : "—"}</span>
                </div>
              </section>
            </div>

            <SheetFooter className="border-t p-5">
              <Button asChild>
                <Link href={`/app/messages?chat=${store.id}`} onClick={() => onOpenChange(false)}>
                  <MessageSquare />
                  Написать
                </Link>
              </Button>
              <ComplaintButton targetType="store" targetId={store.id} targetName={store.name} />
              <SheetClose asChild>
                <Button variant="outline">Закрыть</Button>
              </SheetClose>
            </SheetFooter>
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}

function Contact({
  icon: Icon,
  value,
  href,
  external = false,
}: {
  icon: typeof MapPin;
  value: string;
  href?: string;
  external?: boolean;
}) {
  return (
    <div className="flex items-center gap-2.5 text-sm">
      <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      {href ? (
        <a
          href={href}
          className="truncate hover:underline"
          {...(external ? { target: "_blank", rel: "noreferrer" } : {})}
        >
          {value}
        </a>
      ) : (
        <span className="truncate">{value}</span>
      )}
    </div>
  );
}
