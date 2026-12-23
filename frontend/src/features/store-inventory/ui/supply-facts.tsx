import { countryName } from "@/features/prices/domain/places";
import { integer, money } from "@/features/store-portal/domain/format";

import type { StoreProduct } from "../domain/product";
import { type ProductSupply, priceRule } from "../domain/supply";

/** Поставщик позиции в карточке товара: у кого берётся, сколько есть и что ещё не закуплено. */
export function SupplyFacts({ supply }: { supply: ProductSupply }) {
  const facts = [
    { label: "Поставщик", value: supply.supplierName || "—" },
    { label: "Цена поставщика", value: supply.price === null ? "—" : money(supply.price) },
    { label: "Доступно у поставщика", value: integer(supply.offered) },
    { label: "Своих единиц", value: integer(supply.ownUnits) },
    ...(supply.balance < 0 ? [{ label: "Продано, не закуплено", value: integer(-supply.balance) }] : []),
    ...(supply.incoming > 0 ? [{ label: "Едет от поставщиков", value: integer(supply.incoming) }] : []),
  ];
  return (
    <section aria-label="Трансляция" className="flex flex-col gap-3 rounded-lg border p-3 text-sm">
      <dl className="grid grid-cols-2 gap-3">
        {facts.map((fact) => (
          <div key={fact.label} className="min-w-0">
            <dt className="text-muted-foreground text-xs">{fact.label}</dt>
            <dd className="truncate font-medium tabular-nums">{fact.value}</dd>
          </div>
        ))}
      </dl>
      <p className="text-muted-foreground text-xs">
        {priceRule(supply) ?? "Цена по общей наценке магазина"}
        {supply.suppliers > 1 ? ` · товар есть у ${integer(supply.suppliers)} поставщиков` : ""}
      </p>
      {supply.belowCost ? (
        <p className="text-destructive text-xs">
          Цена реализации ниже цены поставщика: его единицы не продаются, пока цена не выше закупки.
        </p>
      ) : null}
    </section>
  );
}

/** Такой же товар есть у поставщиков, но страна своего не указана: выбор страны объединит позиции. */
export function SimilarCountries({
  product,
  onCountry,
}: {
  product: StoreProduct;
  onCountry: (country: string) => void;
}) {
  if (product.similarCountries.length === 0) return null;
  const names = product.similarCountries.map(countryName);
  return (
    <div className="flex flex-col gap-2 rounded-lg border p-3 text-sm">
      <p>
        Такой же товар есть у поставщиков. Укажите страну своего, чтобы объединить остатки
        {product.source === "manual" ? ":" : ` (${names.join(", ")}).`}
      </p>
      {product.source === "manual" ? (
        <div className="flex flex-wrap gap-2">
          {names.map((name) => (
            <button
              key={name}
              type="button"
              onClick={() => onCountry(name)}
              className="rounded-md border px-2 py-1 text-xs hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
            >
              {name}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
