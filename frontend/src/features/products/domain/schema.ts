/** The catalogue's storage schema, as the SQL console's ER diagram shows it. */
export type SchemaKey = "PK" | "FK" | "PK, FK" | "UK";

export type SchemaColumn = {
  name: string;
  type: string;
  key?: SchemaKey;
};

export type SchemaTable = {
  name: string;
  columns: readonly SchemaColumn[];
};

export type SchemaRelation = {
  from: string;
  to: string;
  kind: "one-to-many" | "one-to-one" | "many-to-many";
  label: string;
  dashed?: boolean;
};

export const CATALOG_SCHEMA: readonly SchemaTable[] = [
  {
    name: "vendors",
    columns: [
      { name: "id", type: "uuid", key: "PK" },
      { name: "org_id", type: "uuid" },
      { name: "name", type: "text" },
      { name: "normalized_name", type: "text", key: "UK" },
      { name: "created_at", type: "timestamptz" },
    ],
  },
  {
    name: "price_lists",
    columns: [
      { name: "id", type: "uuid", key: "PK" },
      { name: "org_id", type: "uuid" },
      { name: "vendor_id", type: "uuid", key: "FK" },
      { name: "kind", type: "text" },
      { name: "file_name", type: "text" },
      { name: "status", type: "text" },
      { name: "items_count", type: "int" },
      { name: "uploaded_at", type: "timestamptz" },
    ],
  },
  {
    name: "price_list_imports",
    columns: [
      { name: "id", type: "uuid", key: "PK" },
      { name: "org_id", type: "uuid" },
      { name: "price_list_id", type: "uuid", key: "FK" },
      { name: "status", type: "text" },
      { name: "stats", type: "jsonb" },
      { name: "errors", type: "jsonb" },
      { name: "started_at", type: "timestamptz" },
      { name: "finished_at", type: "timestamptz" },
    ],
  },
  {
    name: "catalog_products",
    columns: [
      { name: "id", type: "uuid", key: "PK" },
      { name: "org_id", type: "uuid" },
      { name: "key", type: "text", key: "UK" },
      { name: "name", type: "text" },
      { name: "brand", type: "text" },
      { name: "storage", type: "text" },
      { name: "color", type: "text" },
      { name: "category", type: "text" },
      { name: "updated_at", type: "timestamptz" },
    ],
  },
  {
    name: "product_offers",
    columns: [
      { name: "id", type: "uuid", key: "PK" },
      { name: "org_id", type: "uuid" },
      { name: "product_id", type: "uuid", key: "FK" },
      { name: "price_list_id", type: "uuid", key: "FK" },
      { name: "vendor_id", type: "uuid", key: "FK" },
      { name: "price", type: "numeric" },
      { name: "currency", type: "text" },
      { name: "price_date", type: "date" },
      { name: "in_stock", type: "bool" },
      { name: "stock", type: "int" },
      { name: "sku", type: "text" },
      { name: "place_kind", type: "text" },
      { name: "place_code", type: "text" },
      { name: "place_emoji", type: "text" },
      { name: "source_name", type: "text" },
      { name: "source_sheet", type: "text" },
      { name: "source_row", type: "int" },
      { name: "match_method", type: "text" },
      { name: "match_confidence", type: "numeric" },
      { name: "raw_line", type: "text" },
      { name: "uploaded_at", type: "timestamptz" },
    ],
  },
  {
    name: "catalog_product_aliases",
    columns: [
      { name: "id", type: "uuid", key: "PK" },
      { name: "org_id", type: "uuid" },
      { name: "product_id", type: "uuid", key: "FK" },
      { name: "name", type: "text" },
      { name: "normalized", type: "text", key: "UK" },
      { name: "method", type: "text" },
      { name: "confidence", type: "numeric" },
      { name: "created_at", type: "timestamptz" },
    ],
  },
  {
    name: "markup_rules",
    columns: [
      { name: "id", type: "uuid", key: "PK" },
      { name: "org_id", type: "uuid" },
      { name: "scope", type: "text" },
      { name: "target", type: "text" },
      { name: "kind", type: "text" },
      { name: "value", type: "numeric" },
      { name: "active", type: "bool" },
      { name: "priority", type: "int" },
    ],
  },
  {
    name: "markup_overrides",
    columns: [
      { name: "org_id", type: "uuid", key: "PK" },
      { name: "product_id", type: "uuid", key: "PK, FK" },
      { name: "kind", type: "text" },
      { name: "value", type: "numeric" },
      { name: "updated_at", type: "timestamptz" },
    ],
  },
  {
    name: "market_listings",
    columns: [
      { name: "id", type: "uuid", key: "PK" },
      { name: "org_id", type: "uuid" },
      { name: "product_id", type: "uuid", key: "FK" },
      { name: "best_offer_id", type: "uuid" },
      { name: "name", type: "text" },
      { name: "brand", type: "text" },
      { name: "purchase_price", type: "numeric" },
      { name: "sale_price", type: "numeric" },
      { name: "stock", type: "int" },
      { name: "category", type: "text" },
      { name: "currency", type: "text" },
      { name: "updated_at", type: "timestamptz" },
    ],
  },
] as const;

export const CATALOG_RELATIONS: readonly SchemaRelation[] = [
  { from: "vendors", to: "price_lists", kind: "one-to-many", label: "поставщик" },
  { from: "price_lists", to: "price_list_imports", kind: "one-to-many", label: "разбор" },
  { from: "price_lists", to: "product_offers", kind: "one-to-many", label: "прайс" },
  { from: "catalog_products", to: "product_offers", kind: "one-to-many", label: "товар" },
  { from: "catalog_products", to: "market_listings", kind: "one-to-many", label: "витрина" },
  { from: "product_offers", to: "market_listings", kind: "one-to-one", label: "лучшее предложение" },
  { from: "catalog_products", to: "markup_overrides", kind: "one-to-one", label: "своя наценка" },
  { from: "catalog_products", to: "catalog_product_aliases", kind: "one-to-many", label: "варианты названий" },
  { from: "markup_rules", to: "catalog_products", kind: "many-to-many", label: "правило" },
  { from: "market_listings", to: "products", kind: "one-to-one", label: "представление", dashed: true },
] as const;

/** Tables that belong to the catalogue but sit outside the core import/offer picture. */
export const CATALOG_AUXILIARY = [
  "catalog_views",
  "catalog_exports",
  "catalog_automation",
  "catalog_runs",
]; /** Mermaid `erDiagram` text for the tables and their foreign keys. */
export function schemaEr(): string {
  const lines = ["erDiagram"];
  for (const table of CATALOG_SCHEMA) {
    lines.push(`  ${table.name} {`);
    for (const column of table.columns) {
      lines.push(`    ${column.type} ${column.name}${column.key ? ` ${column.key}` : ""}`);
    }
    lines.push("  }");
  }
  for (const relation of CATALOG_RELATIONS) {
    const arrow = relation.kind === "one-to-many" ? "||--o{" : relation.kind === "one-to-one" ? "||--o|" : "}o..o{";
    lines.push(`  ${relation.from} ${arrow} ${relation.to} : "${relation.label}"`);
  }
  return lines.join("\n");
}
