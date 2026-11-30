import { Mail, MapPin, Phone, User } from "lucide-react";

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

import type { Store } from "../domain/store";
import { date, initials, integer, money } from "./format";
import { StoreStatusBadge } from "./status-badge";

/** The client card behind a table row: contacts, address, plan and the month's figures. */
export function StoreSheet({ store, onOpenChange }: { store: Store | null; onOpenChange: (open: boolean) => void }) {
  const average = store && store.orders > 0 ? money(Math.round(store.revenue / store.orders)) : "—";

  return (
    <Sheet open={store !== null} onOpenChange={onOpenChange}>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-md">
        {store ? (
          <>
            <SheetHeader className="gap-3 border-b p-5">
              <div className="flex items-center gap-3">
                <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-muted font-medium text-muted-foreground text-sm">
                  {initials(store.name)}
                </span>
                <div className="min-w-0">
                  <SheetTitle className="truncate">{store.name}</SheetTitle>
                  <SheetDescription className="truncate">
                    {store.city} · {store.profile}
                  </SheetDescription>
                </div>
              </div>
              <StoreStatusBadge status={store.status} className="w-fit" />
            </SheetHeader>

            <div className="flex flex-col gap-6 p-5">
              <div className="grid grid-cols-2 gap-4">
                <Metric label="Заказы за месяц" value={integer(store.orders)} />
                <Metric label="Оборот за месяц" value={money(store.revenue)} />
                <Metric label="Средний чек" value={average} />
                <Metric label="Товаров в каталоге" value={integer(store.products)} />
              </div>

              <section className="flex flex-col gap-3">
                <h3 className="font-medium text-sm">Контакты</h3>
                <Contact icon={User} value={store.contact} />
                <Contact icon={Phone} value={store.phone} href={`tel:${store.phone.replace(/[^\d+]/g, "")}`} />
                <Contact icon={Mail} value={store.email} href={`mailto:${store.email}`} />
                <Contact icon={MapPin} value={`${store.city}, ${store.address}`} />
              </section>

              <section className="flex flex-col gap-2 rounded-lg border bg-muted/30 p-4">
                <div className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-muted-foreground">Тариф</span>
                  <span className="font-medium">{store.plan}</span>
                </div>
                <div className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-muted-foreground">Клиент с</span>
                  <span className="font-medium">{date(store.registeredAt)}</span>
                </div>
              </section>
            </div>

            <SheetFooter className="border-t p-5">
              <Button asChild>
                <a href={`mailto:${store.email}`}>
                  <Mail />
                  Написать письмо
                </a>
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

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-muted-foreground text-xs">{label}</span>
      <span className="font-medium tabular-nums">{value}</span>
    </div>
  );
}

function Contact({ icon: Icon, value, href }: { icon: typeof Mail; value: string; href?: string }) {
  return (
    <div className="flex items-center gap-2.5 text-sm">
      <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      {href ? (
        <a href={href} className="truncate hover:underline">
          {value}
        </a>
      ) : (
        <span className="truncate">{value}</span>
      )}
    </div>
  );
}
