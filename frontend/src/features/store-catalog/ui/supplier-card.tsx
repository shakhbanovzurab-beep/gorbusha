import { Boxes, ChevronRight, MapPin, Phone, Send, Star, User } from "lucide-react";

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { ProductCategory } from "@/features/prices/domain/categories";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";
import { compactMoney, initials, integer } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import { SUPPLIER_STATUS_LABELS, SUPPLIER_STATUS_STYLE, type SupplierProfile } from "../domain/supplier";

/** One real partner in the directory: who they are, what they stock and how to reach them. */
export function SupplierCard({
  supplier,
  onOpen,
}: {
  supplier: SupplierProfile;
  onOpen: (supplier: SupplierProfile) => void;
}) {
  return (
    <Card className="group flex flex-col gap-4 p-5 shadow-xs transition-colors hover:border-foreground/20">
      <div className="flex items-start gap-3">
        <Avatar className="size-11 rounded-xl">
          {supplier.avatarUrl ? (
            <AvatarImage src={supplier.avatarUrl} alt="" className="rounded-xl object-cover" />
          ) : null}
          <AvatarFallback className="rounded-xl font-semibold text-muted-foreground text-sm">
            {initials(supplier.name)}
          </AvatarFallback>
        </Avatar>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="truncate font-semibold">{supplier.name}</h2>
            <span
              className={`inline-flex shrink-0 rounded-md border px-1.5 py-0.5 text-[11px] ${SUPPLIER_STATUS_STYLE[supplier.status]}`}
            >
              {SUPPLIER_STATUS_LABELS[supplier.status]}
            </span>
          </div>
          {supplier.rating !== null || supplier.city ? (
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-muted-foreground text-xs">
              {supplier.rating !== null ? (
                <span className="inline-flex items-center gap-1">
                  <Star className="size-3 fill-amber-400 text-amber-400" aria-hidden="true" />
                  {supplier.rating.toFixed(1)}
                </span>
              ) : null}
              {supplier.city ? (
                <span className="inline-flex items-center gap-1">
                  <MapPin className="size-3" aria-hidden="true" />
                  {supplier.city}
                </span>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>

      <p className="line-clamp-2 text-muted-foreground text-sm">
        {supplier.categories.length > 0
          ? supplier.categories.map((category) => CATEGORY_LABELS[category as ProductCategory]).join(", ")
          : "Поставщик каталога"}
      </p>

      <SupplierContacts supplier={supplier} />

      <dl className="grid grid-cols-3 gap-px overflow-hidden rounded-lg border bg-border">
        <div className="flex flex-col gap-0.5 bg-card px-3 py-2">
          <dt className="text-[11px] text-muted-foreground">Товаров</dt>
          <dd className="font-medium text-sm tabular-nums">{integer(supplier.products)}</dd>
        </div>
        <div className="flex flex-col gap-0.5 bg-card px-3 py-2">
          <dt className="text-[11px] text-muted-foreground">От</dt>
          <dd className="font-medium text-sm tabular-nums">
            {supplier.minPrice === null ? "—" : compactMoney(supplier.minPrice)}
          </dd>
        </div>
        <div className="flex flex-col gap-0.5 bg-card px-3 py-2">
          <dt className="text-[11px] text-muted-foreground">Мин. заказ</dt>
          <dd className="font-medium text-sm tabular-nums">
            {supplier.minOrder > 0 ? compactMoney(supplier.minOrder) : "нет"}
          </dd>
        </div>
      </dl>

      {supplier.categories.length > 0 ? (
        <div className="flex flex-wrap gap-1">
          {supplier.categories.slice(0, 3).map((category) => (
            <Badge key={category} variant="secondary" className="font-normal">
              {CATEGORY_LABELS[category as ProductCategory]}
            </Badge>
          ))}
          {supplier.categories.length > 3 ? (
            <Badge variant="outline" className="font-normal">
              +{supplier.categories.length - 3}
            </Badge>
          ) : null}
        </div>
      ) : null}

      <div className="mt-auto flex flex-wrap items-center gap-2">
        <Button asChild size="sm" className="flex-1">
          <Link href={`/store/products?supplier=${supplier.id}`}>
            <Boxes />
            Смотреть товары
          </Link>
        </Button>
        <Button type="button" variant="outline" size="sm" onClick={() => onOpen(supplier)}>
          Подробнее
          <ChevronRight className="rtl:-scale-x-100" />
        </Button>
      </div>
    </Card>
  );
}

function SupplierContacts({ supplier }: { supplier: SupplierProfile }) {
  if (!supplier.contactName && !supplier.phone && !supplier.telegramUsername) return null;

  return (
    <div className="flex flex-col gap-1.5 border-t pt-3 text-muted-foreground text-xs">
      {supplier.contactName ? (
        <span className="flex items-center gap-1.5">
          <User className="size-3 shrink-0" aria-hidden="true" />
          <span className="truncate">{supplier.contactName}</span>
        </span>
      ) : null}
      {supplier.phone ? (
        <span className="flex items-center gap-1.5">
          <Phone className="size-3 shrink-0" aria-hidden="true" />
          <span className="truncate tabular-nums">{supplier.phone}</span>
        </span>
      ) : null}
      {supplier.telegramUsername ? (
        <span className="flex items-center gap-1.5">
          <Send className="size-3 shrink-0" aria-hidden="true" />
          <span className="truncate">@{supplier.telegramUsername.replace(/^@/, "")}</span>
        </span>
      ) : null}
    </div>
  );
}
