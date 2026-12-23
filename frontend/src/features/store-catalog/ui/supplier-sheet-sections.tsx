import { MapPin, Phone, Send, Star, User } from "lucide-react";

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import type { ProductCategory } from "@/features/prices/domain/categories";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";
import { money, shortDate, stockLabel } from "@/features/products/model/format";
import { initials, integer } from "@/features/store-portal/domain/format";

import { SUPPLIER_STATUS_LABELS, SUPPLIER_STATUS_STYLE, type SupplierProfile } from "../domain/supplier";
import type { SupplierSheetProduct } from "../model/supplier-products";

/** The partner's name, status, rating and city. */
export function SupplierHeader({ supplier }: { supplier: SupplierProfile }) {
  return (
    <SheetHeader className="gap-3 border-b p-5 pe-12">
      <div className="flex items-start gap-3">
        <Avatar className="size-11 rounded-xl">
          {supplier.avatarUrl ? (
            <AvatarImage src={supplier.avatarUrl} alt="" className="rounded-xl object-cover" />
          ) : null}
          <AvatarFallback className="rounded-xl font-semibold text-muted-foreground text-sm">
            {initials(supplier.name)}
          </AvatarFallback>
        </Avatar>
        <div className="min-w-0">
          <SheetTitle className="truncate">{supplier.name}</SheetTitle>
          {supplier.city ? <SheetDescription className="truncate">{supplier.city}</SheetDescription> : null}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`inline-flex rounded-md border px-1.5 py-0.5 text-xs ${SUPPLIER_STATUS_STYLE[supplier.status]}`}
        >
          {SUPPLIER_STATUS_LABELS[supplier.status]}
        </span>
        {supplier.rating !== null ? (
          <Badge variant="outline" className="gap-1 font-normal">
            <Star className="size-3 fill-amber-400 text-amber-400" aria-hidden="true" />
            {supplier.rating.toFixed(1)}
          </Badge>
        ) : null}
        {supplier.city ? (
          <Badge variant="outline" className="gap-1 font-normal">
            <MapPin className="size-3" aria-hidden="true" />
            {supplier.city}
          </Badge>
        ) : null}
      </div>
    </SheetHeader>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-muted-foreground text-xs">{label}</dt>
      <dd className="font-medium tabular-nums">{value}</dd>
    </div>
  );
}

/** Catalogue numbers and the contacts of the partner. */
export function SupplierDetails({ supplier }: { supplier: SupplierProfile }) {
  return (
    <>
      <p className="text-muted-foreground text-sm">
        {supplier.categories.length > 0
          ? `Категории: ${supplier.categories.map((category) => CATEGORY_LABELS[category as ProductCategory]).join(", ")}.`
          : "Поставщик каталога."}
      </p>

      <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-3">
        <Metric label="Товаров" value={integer(supplier.products)} />
        <Metric label="Предложений" value={integer(supplier.offers)} />
        <Metric label="Минимальная цена" value={supplier.minPrice === null ? "—" : money(supplier.minPrice)} />
        <Metric label="Максимальная цена" value={supplier.maxPrice === null ? "—" : money(supplier.maxPrice)} />
        <Metric label="Обновлено" value={supplier.updatedAt ? shortDate(supplier.updatedAt) : "—"} />
      </dl>

      <section className="flex flex-col gap-3">
        <h3 className="font-medium text-sm">Контакты</h3>
        <Contact icon={User} value={supplier.contactName || "Контактное лицо не указано"} />
        <Contact
          icon={Phone}
          value={supplier.phone || "Телефон не указан"}
          href={supplier.phone ? `tel:${supplier.phone.replace(/[^\d+]/g, "")}` : undefined}
        />
        <Contact
          icon={Send}
          value={supplier.telegramUsername ? `@${supplier.telegramUsername.replace(/^@/, "")}` : "Telegram не указан"}
          href={
            supplier.telegramUsername
              ? `https://t.me/${encodeURIComponent(supplier.telegramUsername.replace(/^@/, ""))}`
              : undefined
          }
          external
        />
      </section>

      <section className="flex flex-col gap-2 rounded-lg border bg-muted/30 p-4 text-sm">
        <div className="flex items-center justify-between gap-3">
          <span className="text-muted-foreground">Минимальный заказ</span>
          <span className="font-medium">{supplier.minOrder > 0 ? money(supplier.minOrder) : "без ограничения"}</span>
        </div>
        {supplier.categories.length > 0 ? (
          <div className="flex flex-wrap gap-1 pt-1">
            {supplier.categories.map((category) => (
              <Badge key={category} variant="secondary" className="font-normal">
                {CATEGORY_LABELS[category as ProductCategory]}
              </Badge>
            ))}
          </div>
        ) : null}
      </section>
    </>
  );
}

/** The first goods of the supplier's current price list. */
export function SupplierProducts({ products }: { products: SupplierSheetProduct[] }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="font-medium text-sm">Товары поставщика</h3>
      {products.length === 0 ? (
        <p className="rounded-lg border border-dashed px-3 py-6 text-center text-muted-foreground text-sm">
          Поставщик пока не загрузил прайс.
        </p>
      ) : (
        <ul className="flex flex-col divide-y rounded-lg border text-sm">
          {products.slice(0, 8).map((product) => (
            <li key={product.key} className="flex items-start justify-between gap-3 px-3 py-2">
              <div className="min-w-0">
                <p className="truncate font-medium">{product.name}</p>
                <p className="truncate text-muted-foreground text-xs">
                  {CATEGORY_LABELS[product.category]} · {product.sku ?? "без артикула"}
                </p>
              </div>
              <div className="shrink-0 text-end">
                <p className="font-medium tabular-nums">{money(product.price)}</p>
                <p className="text-muted-foreground text-xs">остаток: {stockLabel(product.stock)}</p>
              </div>
            </li>
          ))}
        </ul>
      )}
      {products.length > 8 ? (
        <p className="text-muted-foreground text-xs">И ещё {integer(products.length - 8)} товаров в каталоге.</p>
      ) : null}
    </section>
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
