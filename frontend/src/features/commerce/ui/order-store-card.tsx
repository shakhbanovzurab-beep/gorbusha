import { MapPin, Phone, Send } from "lucide-react";

import type { Order } from "../domain/orders";

/** The store's contact card inside a supplier order: profile, contact, phone, Telegram and address. */
export function OrderStoreCard({ order }: { order: Order }) {
  const telegram = order.telegram.replace(/^@/, "");
  const place = order.address || order.city;
  return (
    <section className="flex flex-col gap-3 rounded-lg border bg-muted/30 p-4">
      <h3 className="font-medium text-sm">Магазин</h3>
      {order.profile ? <p className="whitespace-pre-wrap text-muted-foreground text-sm">{order.profile}</p> : null}
      <p className="text-sm">{order.contact}</p>
      {order.phone ? (
        <a
          href={`tel:${order.phone.replace(/[^\d+]/g, "")}`}
          className="flex items-center gap-2 text-sm hover:underline"
        >
          <Phone className="size-4 text-muted-foreground" aria-hidden="true" />
          {order.phone}
        </a>
      ) : null}
      {telegram ? (
        <a
          href={`https://t.me/${encodeURIComponent(telegram)}`}
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-2 text-sm hover:underline"
        >
          <Send className="size-4 text-muted-foreground" aria-hidden="true" />@{telegram}
        </a>
      ) : null}
      {place ? (
        <p className="flex items-start gap-2 text-muted-foreground text-sm">
          <MapPin className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {place}
        </p>
      ) : null}
    </section>
  );
}
