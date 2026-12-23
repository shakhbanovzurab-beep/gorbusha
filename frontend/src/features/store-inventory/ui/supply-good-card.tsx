"use client";

import { Switch } from "@/components/ui/switch";
import { countryName } from "@/features/prices/domain/places";
import { countryFlag } from "@/features/products/model/format";
import { integer, money } from "@/features/store-portal/domain/format";

import type { SupplyGood, SupplyOffer } from "../domain/supply";
import { useSupplyDecision } from "../model/use-supply";
import { SupplyMarkupField } from "./supply-markup-field";

/** Один товар поставщиков: показ в витрине, выбор поставщика и своя наценка. */
export function SupplyGoodCard({ good }: { good: SupplyGood }) {
  const decision = useSupplyDecision();
  const titleId = `supply-good-${good.sku}`;
  const traits = [
    good.memory,
    good.color,
    good.country ? `${countryFlag(good.country)} ${countryName(good.country)}`.trim() : "Страна не указана",
  ].filter(Boolean);
  const choose = (supplierId: string | null) => decision.mutate({ skus: [good.sku], supplier_id: supplierId });

  return (
    <li className="flex flex-col gap-3 rounded-lg border p-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p id={titleId} className="break-words font-medium text-sm">
            {good.name}
          </p>
          <p className="text-muted-foreground text-xs">
            {traits.join(" · ")}
            {good.ownUnits > 0 ? ` · своих: ${integer(good.ownUnits)}` : ""}
          </p>
        </div>
        <Switch
          checked={good.broadcast}
          disabled={decision.isPending}
          onCheckedChange={(included) => decision.mutate({ skus: [good.sku], included })}
          aria-label={`Показывать в витрине: ${good.name}`}
        />
      </div>

      <fieldset disabled={decision.isPending} aria-labelledby={titleId} className="grid gap-1 sm:grid-cols-2">
        {good.offers.length > 1 ? (
          <OfferChoice name={good.sku} checked={good.preferredSupplierId === null} onChoose={() => choose(null)}>
            <span className="flex-1">Автоматически: у кого дешевле</span>
          </OfferChoice>
        ) : null}
        {good.offers.map((offer) => (
          <OfferChoice
            key={offer.supplierId}
            name={good.sku}
            checked={good.offers.length === 1 || good.preferredSupplierId === offer.supplierId}
            disabled={offer.excluded}
            onChoose={() => choose(offer.supplierId)}
          >
            <OfferFacts offer={offer} />
          </OfferChoice>
        ))}
      </fieldset>

      <SupplyMarkupField
        key={`${good.markup?.value ?? ""}:${good.fixedPrice ?? ""}`}
        good={good}
        pending={decision.isPending}
        onSave={(price) => decision.mutate({ skus: [good.sku], price })}
      />
    </li>
  );
}

function OfferChoice({
  name,
  checked,
  disabled,
  onChoose,
  children,
}: {
  name: string;
  checked: boolean;
  disabled?: boolean;
  onChoose: () => void;
  children: React.ReactNode;
}) {
  return (
    <label className="flex min-w-0 cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-muted has-disabled:cursor-not-allowed has-disabled:opacity-60 has-focus-visible:outline-2 has-focus-visible:outline-ring">
      <input
        type="radio"
        name={`supplier-${name}`}
        checked={checked}
        disabled={disabled}
        onChange={onChoose}
        className="size-4 shrink-0 accent-primary outline-none"
      />
      {children}
    </label>
  );
}

function OfferFacts({ offer }: { offer: SupplyOffer }) {
  return (
    <>
      <span className="min-w-0 flex-1 truncate">
        {offer.supplierName}
        <span className="text-muted-foreground text-xs tabular-nums">
          {offer.excluded ? " · выключен" : ` · ${integer(offer.available)} шт`}
        </span>
      </span>
      <span
        className={offer.chosen ? "shrink-0 font-medium tabular-nums" : "shrink-0 text-muted-foreground tabular-nums"}
      >
        {money(offer.price)}
      </span>
    </>
  );
}
