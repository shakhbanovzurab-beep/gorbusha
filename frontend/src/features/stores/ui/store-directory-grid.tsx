import { CalendarDays, MapPin, Phone, Send, User } from "lucide-react";

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";

import type { StoreDirectoryItem } from "../domain/directory";
import { date, initials } from "./format";
import { StoreStatusBadge } from "./status-badge";

/** Сетка магазинов: квадратная карточка, клик по ней открывает карточку справа. */
export function StoreDirectoryGrid({
  stores,
  onOpen,
}: {
  stores: StoreDirectoryItem[];
  onOpen: (store: StoreDirectoryItem) => void;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5">
      {stores.map((store) => (
        <button
          key={store.id}
          type="button"
          aria-label={`Открыть карточку ${store.name}`}
          onClick={() => onOpen(store)}
          className="flex h-full min-h-64 min-w-0 cursor-pointer flex-col overflow-hidden rounded-xl border bg-card p-4 text-start transition-colors hover:border-foreground/20 hover:bg-muted/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <span className="flex items-start gap-3">
            <Avatar className="size-10 rounded-lg">
              {store.avatar_url ? (
                <AvatarImage src={store.avatar_url} alt="" className="rounded-lg object-cover" />
              ) : null}
              <AvatarFallback className="rounded-lg font-medium text-muted-foreground text-xs">
                {initials(store.name)}
              </AvatarFallback>
            </Avatar>
            <span className="min-w-0 flex-1">
              <span className="block truncate font-medium">{store.name}</span>
              <span className="mt-0.5 flex items-center gap-1 truncate text-muted-foreground text-xs">
                <MapPin className="size-3 shrink-0" aria-hidden="true" />
                {store.address || store.city || "Адрес не указан"}
              </span>
            </span>
          </span>

          <span className="mt-3 line-clamp-3 text-muted-foreground text-sm">
            {store.profile || "Описание магазина не заполнено."}
          </span>

          <span className="mt-auto flex flex-col gap-1.5 border-t pt-3">
            <span className="flex items-center gap-1.5 text-muted-foreground text-xs">
              <User className="size-3 shrink-0" aria-hidden="true" />
              <span className="truncate">{store.contact_name || "Контакт не указан"}</span>
            </span>
            <span className="flex items-center gap-1.5 text-muted-foreground text-xs">
              <Phone className="size-3 shrink-0" aria-hidden="true" />
              <span className="truncate tabular-nums">{store.phone || "Телефон не указан"}</span>
            </span>
            <span className="flex items-center gap-1.5 text-muted-foreground text-xs">
              <Send className="size-3 shrink-0" aria-hidden="true" />
              <span className="truncate">
                {store.telegram_username ? `@${store.telegram_username.replace(/^@/, "")}` : "Telegram не указан"}
              </span>
            </span>
            <span className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-muted-foreground text-xs">
                <CalendarDays className="size-3 shrink-0" aria-hidden="true" />
                {store.registered_at ? date(store.registered_at) : "—"}
              </span>
              <StoreStatusBadge status={store.status} />
            </span>
          </span>
        </button>
      ))}
    </div>
  );
}
