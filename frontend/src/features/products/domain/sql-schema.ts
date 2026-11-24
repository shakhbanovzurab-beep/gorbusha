import { CATALOG_SCHEMA, type SchemaTable } from "./schema";

const PRODUCTS_VIEW: SchemaTable = {
  name: "products",
  columns: [
    { name: "name", type: "text" },
    { name: "brand", type: "text" },
    { name: "category", type: "text" },
    { name: "best_price", type: "numeric" },
    { name: "best_supplier", type: "text" },
    { name: "country", type: "text" },
    { name: "offers_count", type: "bigint" },
    { name: "stock", type: "int" },
    { name: "markup", type: "numeric" },
    { name: "sale_price", type: "numeric" },
    { name: "margin", type: "numeric" },
    { name: "updated_at", type: "timestamptz" },
  ],
};

const AUXILIARY_SCHEMA: readonly SchemaTable[] = [
  {
    name: "catalog_views",
    columns: [
      { name: "id", type: "uuid", key: "PK" },
      { name: "org_id", type: "uuid" },
      { name: "user_id", type: "uuid" },
      { name: "name", type: "text" },
      { name: "filters", type: "jsonb" },
      { name: "sort", type: "jsonb" },
      { name: "system", type: "bool" },
      { name: "created_at", type: "timestamptz" },
      { name: "updated_at", type: "timestamptz" },
    ],
  },
  {
    name: "catalog_exports",
    columns: [
      { name: "id", type: "uuid", key: "PK" },
      { name: "org_id", type: "uuid" },
      { name: "user_id", type: "uuid" },
      { name: "state", type: "text" },
      { name: "format", type: "text" },
      { name: "scope", type: "text" },
      { name: "object_key", type: "text" },
      { name: "size_bytes", type: "int" },
      { name: "created_at", type: "timestamptz" },
      { name: "finished_at", type: "timestamptz" },
      { name: "expires_at", type: "timestamptz" },
    ],
  },
  {
    name: "catalog_automation",
    columns: [
      { name: "org_id", type: "uuid", key: "PK" },
      { name: "auto_update", type: "bool" },
      { name: "schedule", type: "text" },
      { name: "recalc", type: "bool" },
      { name: "new_items", type: "bool" },
      { name: "notify", type: "bool" },
      { name: "threshold", type: "int" },
      { name: "notify_new_vendors", type: "bool" },
      { name: "updated_at", type: "timestamptz" },
    ],
  },
  {
    name: "catalog_runs",
    columns: [
      { name: "id", type: "uuid", key: "PK" },
      { name: "org_id", type: "uuid" },
      { name: "at", type: "timestamptz" },
      { name: "action", type: "text" },
      { name: "ok", type: "bool" },
      { name: "detail", type: "text" },
    ],
  },
  {
    name: "analytics_catalog_health",
    columns: [
      { name: "account_id", type: "uuid", key: "PK" },
      { name: "day", type: "date", key: "PK" },
      { name: "products", type: "int" },
      { name: "in_stock", type: "int" },
      { name: "out_of_stock", type: "int" },
      { name: "no_stock", type: "int" },
      { name: "last_import_at", type: "timestamptz" },
    ],
  },
];

/** Every table the SQL console may query: the ER tables, the products view and the auxiliary ones. */
export const SQL_SCHEMA: readonly SchemaTable[] = [PRODUCTS_VIEW, ...CATALOG_SCHEMA, ...AUXILIARY_SCHEMA];
