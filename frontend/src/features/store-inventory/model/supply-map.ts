import type { ProductSupplyOut, SupplyGoodOut, SupplyNeedListOut, SupplyOverviewOut } from "../api/supply-api";
import type { ProductSupply, SupplyGood, SupplyMarkup, SupplyNeed, SupplyOverview } from "../domain/supply";

const amount = (value: string | null): number | null => (value === null ? null : Number(value));

const markupOf = (markup: { kind: string; value: string } | null): SupplyMarkup | null =>
  markup === null ? null : { kind: markup.kind, value: Number(markup.value) };

export const productSupplyOf = (row: ProductSupplyOut): ProductSupply => ({
  sku: row.sku,
  broadcast: row.broadcast,
  supplierName: row.supplier_name,
  price: amount(row.price),
  offered: row.offered,
  ownUnits: row.own_units,
  balance: row.balance,
  incoming: row.incoming,
  suppliers: row.suppliers,
  belowCost: row.below_cost,
  markup: markupOf(row.markup),
  fixedPrice: amount(row.fixed_price),
});

export const overviewOf = (row: SupplyOverviewOut): SupplyOverview => ({
  enabled: row.enabled,
  scope: row.scope,
  suppliers: row.suppliers,
  goods: row.goods,
  broadcast: row.broadcast,
  overlaps: row.overlaps,
  unpriced: row.unpriced,
});

export const goodOf = (row: SupplyGoodOut): SupplyGood => ({
  sku: row.sku,
  name: row.name,
  country: row.country,
  category: row.category,
  memory: row.memory,
  color: row.color,
  offers: row.offers.map((offer) => ({
    supplierId: offer.supplier_id,
    supplierName: offer.supplier_name,
    price: Number(offer.price),
    available: offer.available,
    chosen: offer.chosen,
    excluded: offer.excluded,
  })),
  broadcast: row.broadcast,
  preferredSupplierId: row.preferred_supplier_id,
  markup: markupOf(row.markup),
  fixedPrice: amount(row.fixed_price),
  retailPrice: amount(row.retail_price),
  ownUnits: row.own_units,
});

export const needsOf = (list: SupplyNeedListOut): SupplyNeed[] =>
  list.items.map((need) => ({
    sku: need.sku,
    name: need.name,
    country: need.country,
    quantity: need.quantity,
    lines: need.lines.map((line) => ({
      supplierId: line.supplier_id,
      supplierName: line.supplier_name,
      productId: line.product_id,
      country: line.country,
      name: line.name,
      price: Number(line.price),
      quantity: line.quantity,
    })),
    missing: need.missing,
  }));
