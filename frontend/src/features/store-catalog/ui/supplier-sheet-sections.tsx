import { Boxes, Clock, Mail, MapPin, MessageSquare, Phone, Star, User } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { CATEGORY_LABELS, money, shortDate, stockLabel } from "@/features/products/ui/format";
import { date, initials, integer } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import { SUPPLIER_STATUS_LABELS, SUPPLIER_STATUS_STYLE, type SupplierProfile } from "../domain/supplier";
import type { SupplierStats } from "../model/supplier-stats";
import type { SupplierSheetProduct } from "./supplier-sheet";

/** The partner's name, status, rating and the date they joined the platform. */
export function SupplierHeader({ supplier }: { supplier: SupplierProfile }) {
  return (
    <SheetHeader className="gap-3 border-b p-5 pe-12">
      <div className="flex items-start gap-3">
        <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-muted font-semibold text-muted-foreground text-sm">
          {initials(supplier.name)}
        </span>
        <div className="min-w-0">
          <SheetTitle className="truncate">{supplier.name}</SheetTitle>
          <SheetDescription className="truncate">{supplier.legalName}</SheetDescription>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`inline-flex rounded-md border px-1.5 py-0.5 text-xs ${SUPPLIER_STATUS_STYLE[supplier.status]}`}
        >
          {SUPPLIER_STATUS_LABELS[supplier.status]}
        </span>
        <Badge variant="outline" className="gap-1 font-normal">
          <Star className="size-3 fill-amber-400 text-amber-400" aria-hidden="true" />
          {supplier.rating.toFixed(1)}
        </Badge>
        <span className="text-muted-foreground text-xs">на платформе с {date(supplier.since)}</span>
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

/** Catalogue numbers, contacts and delivery terms of the partner. */
export function SupplierDetails({ supplier, stats }: { supplier: SupplierProfile; stats: SupplierStats | undefined }) {
  return (
    <>
      <p className="text-muted-foreground text-sm">{supplier.description}</p>

      <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-3">
        <Metric label="Товаров" value={integer(stats?.products ?? 0)} />
        <Metric label="Предложений" value={integer(stats?.offers ?? 0)} />
        <Metric label="Прайсов" value={integer(stats?.priceLists ?? 0)} />
        <Metric label="Минимальная цена" value={stats?.minPrice ? money(stats.minPrice) : "—"} />
        <Metric label="Остаток" value={stats ? `${integer(stats.stock)} шт` : "—"} />
        <Metric label="Обновлено" value={stats?.updatedAt ? shortDate(stats.updatedAt) : "—"} />
      </dl>

      <section className="flex flex-col gap-3">
        <h3 className="font-medium text-sm">Контакты</h3>
        <Contact icon={User} value={supplier.contact} />
        <Contact icon={Phone} value={supplier.phone} href={`tel:${supplier.phone.replace(/[^\d+]/g, "")}`} />
        <Contact icon={Mail} value={supplier.email} href={`mailto:${supplier.email}`} />
        <Contact icon={MapPin} value={`${supplier.city}, ${supplier.address}`} />
      </section>

      <section className="flex flex-col gap-2 rounded-lg border bg-muted/30 p-4 text-sm">
        <div className="flex items-center justify-between gap-3">
          <span className="text-muted-foreground">Доставка</span>
          <span className="inline-flex items-center gap-1 font-medium">
            <Clock className="size-3.5" aria-hidden="true" />
            {supplier.deliveryDays} дн.
          </span>
        </div>
        <div className="flex items-center justify-between gap-3">
          <span className="text-muted-foreground">Минимальный заказ</span>
          <span className="font-medium">{supplier.minOrder > 0 ? money(supplier.minOrder) : "без ограничения"}</span>
        </div>
        <div className="flex flex-wrap gap-1 pt-1">
          {supplier.tags.map((tag) => (
            <Badge key={tag} variant="secondary" className="font-normal">
              {tag}
            </Badge>
          ))}
        </div>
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

/** The two ways to move from the partner card to work with them. */
export function SupplierActions({ supplierId }: { supplierId: string }) {
  return (
    <div className="sticky bottom-0 flex flex-wrap gap-2 border-t bg-background p-4">
      <Button asChild className="flex-1">
        <Link href={`/store/products?supplier=${supplierId}`}>
          <Boxes />
          Смотреть товары
        </Link>
      </Button>
      <Button asChild variant="outline">
        <Link href={`/store/messages?chat=${supplierId}`}>
          <MessageSquare />
          Написать
        </Link>
      </Button>
    </div>
  );
}
