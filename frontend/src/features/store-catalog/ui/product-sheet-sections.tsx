import { MessageSquare } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { CatalogOffer } from "@/features/prices/domain/catalog";
import { CATEGORY_LABELS, money, placeLabel, shortDate, stockLabel } from "@/features/products/ui/format";
import { integer } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import { markupLabel, priceWithMarkup, type StoreMarkup } from "../domain/markup";
import type { ProductDetails } from "../model/product-details";
import type { StoreProductRow } from "../model/products";

interface SummaryProps {
  row: StoreProductRow;
  details: ProductDetails;
  markup: StoreMarkup;
}

/** The numbers a buyer checks first: selected purchase, markup, retail, stock and the offer spread. */
export function ProductSummary({ row, details, markup }: SummaryProps) {
  const cards = [
    {
      key: "purchase",
      label: "Закупка",
      value: money(row.price),
      hint: row.price > details.minPrice ? `минимум ${money(details.minPrice)}` : "выбранное предложение",
    },
    { key: "markup", label: "Наценка", value: markupLabel(markup), hint: "магазина" },
    { key: "sale", label: "Продажа", value: money(priceWithMarkup(row.price, markup)), hint: "с наценкой" },
    { key: "stock", label: "Остаток", value: stockLabel(row.stock), hint: "у выбранного поставщика" },
    { key: "suppliers", label: "Поставщиков", value: integer(details.supplierCount), hint: "предлагают товар" },
    { key: "offers", label: "Предложений", value: integer(details.offerCount), hint: "того же товара" },
    {
      key: "spread",
      label: "Разброс цен",
      value: details.spread > 0 ? money(details.spread) : "—",
      hint: details.spread > 0 ? `${money(details.minPrice)} — ${money(details.maxPrice)}` : "одна цена",
    },
    { key: "updated", label: "Обновлено", value: shortDate(row.product.updatedAt), hint: "в каталоге" },
  ];

  return (
    <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {cards.map((card) => (
        <div key={card.key} className="flex min-w-0 flex-col gap-0.5 rounded-lg border bg-muted/20 p-3">
          <span className="text-muted-foreground text-xs">{card.label}</span>
          <span className="font-semibold text-lg leading-tight tabular-nums">{card.value}</span>
          <span className="truncate text-muted-foreground text-xs" title={card.hint}>
            {card.hint}
          </span>
        </div>
      ))}
    </section>
  );
}

/** Every identity field the catalogue keeps for this product, without truncating the values. */
export function ProductIdentity({ row }: { row: StoreProductRow }) {
  const fields = [
    { key: "brand", label: "Бренд", value: row.product.brand },
    { key: "category", label: "Категория", value: CATEGORY_LABELS[row.product.category] },
    { key: "storage", label: "Память", value: row.product.storage?.trim() || "—" },
    { key: "color", label: "Цвет", value: row.product.color?.trim() || "—" },
    { key: "sku", label: "Артикул", value: row.best.sku ?? "—" },
    { key: "country", label: "Страна", value: placeLabel(row.best) },
    { key: "supplier", label: "Поставщик", value: row.best.supplierName },
    { key: "uploaded", label: "Прайс обновлён", value: shortDate(row.best.uploadedAt) },
  ];

  return (
    <section className="flex flex-col gap-3">
      <h3 className="font-medium text-sm">Характеристики</h3>
      <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
        {fields.map((field) => (
          <div key={field.key} className="flex min-w-0 flex-col gap-0.5">
            <dt className="text-muted-foreground text-xs">{field.label}</dt>
            <dd className="break-words font-medium" title={field.value}>
              {field.value}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/** All offers of the product, cheapest first; the row the sheet was opened from stays marked. */
export function ProductOffersTable({
  details,
  markup,
  selectedId,
}: {
  details: ProductDetails;
  markup: StoreMarkup;
  selectedId: string;
}) {
  return (
    <section className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="font-medium text-sm">Все предложения</h3>
        <span className="text-muted-foreground text-xs">отсортированы по цене</span>
      </div>
      <Table className="min-w-[760px]">
        <TableHeader>
          <TableRow>
            <TableHead className="px-3 text-start">Поставщик</TableHead>
            <TableHead className="px-3 text-start">Страна</TableHead>
            <TableHead className="px-3 text-start">Артикул</TableHead>
            <TableHead className="px-3 text-end">Закупка</TableHead>
            <TableHead className="px-3 text-end">Продажа</TableHead>
            <TableHead className="px-3 text-end">Остаток</TableHead>
            <TableHead className="px-3 text-start">Обновлено</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {details.offers.map((offer) => (
            <OfferRow
              key={offer.id}
              offer={offer}
              sale={priceWithMarkup(offer.price, markup)}
              selected={offer.id === selectedId}
              cheapest={offer.price === details.minPrice}
            />
          ))}
        </TableBody>
      </Table>
    </section>
  );
}

function OfferRow({
  offer,
  sale,
  selected,
  cheapest,
}: {
  offer: CatalogOffer;
  sale: number;
  selected: boolean;
  cheapest: boolean;
}) {
  return (
    <TableRow className={selected ? "bg-emerald-500/5" : undefined}>
      <TableCell className="px-3">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
          <span className="max-w-56 truncate font-medium" title={offer.supplierName}>
            {offer.supplierName}
          </span>
          {selected ? (
            <Badge variant="secondary" className="font-normal">
              Выбрано
            </Badge>
          ) : null}
          {cheapest && !selected ? (
            <Badge variant="outline" className="font-normal">
              Минимум
            </Badge>
          ) : null}
        </div>
      </TableCell>
      <TableCell className="px-3">{placeLabel(offer)}</TableCell>
      <TableCell className="px-3 font-mono text-muted-foreground text-xs">{offer.sku ?? "—"}</TableCell>
      <TableCell className="px-3 text-end font-medium tabular-nums">{money(offer.price)}</TableCell>
      <TableCell className="px-3 text-end font-medium tabular-nums">{money(sale)}</TableCell>
      <TableCell className="px-3 text-end text-muted-foreground">{stockLabel(offer.stock)}</TableCell>
      <TableCell className="whitespace-nowrap px-3 text-muted-foreground">{shortDate(offer.uploadedAt)}</TableCell>
    </TableRow>
  );
}

/** Every supplier behind the offers, with a direct way to start a conversation. */
export function ProductSuppliers({ details }: { details: ProductDetails }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="font-medium text-sm">Поставщики</h3>
      <ul className="divide-y rounded-lg border">
        {details.suppliers.map((supplier) => (
          <li key={supplier.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
            <div className="min-w-0">
              <p className="truncate font-medium text-sm" title={supplier.name}>
                {supplier.name}
              </p>
              <p className="text-muted-foreground text-xs">
                {integer(supplier.offers)} предл. · от {money(supplier.minPrice)}
              </p>
            </div>
            <Button asChild size="xs" variant="outline">
              <Link href={`/store/messages?chat=${supplier.id}`}>
                <MessageSquare />
                Написать
              </Link>
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
