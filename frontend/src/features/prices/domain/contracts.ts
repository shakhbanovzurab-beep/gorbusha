/** How far a price list has got through import: the parser is not connected yet, so the demo moves it on its own. */
export type PriceStatus = "processing" | "ready" | "failed";

export interface Supplier {
  id: string;
  name: string;
}

/** What a file is: current stock, a pre-order list, or a supplier's price list. */
export type PriceListKind = "stock" | "preorder" | "price";

/** The kind a filename announces; an unnamed file is a normal price list. */
export function kindOfPriceFile(name: string): PriceListKind {
  const lower = name.toLocaleLowerCase();
  if (/предзаказ|pre[\s-]?order/.test(lower)) return "preorder";
  if (/в\s+наличи|наличи|stock|остат/.test(lower)) return "stock";
  return "price";
}

export interface PriceList {
  id: string;
  kind: PriceListKind;
  file_name: string;
  /** Bytes, as the browser reports them. */
  file_size: number;
  supplier_id: string;
  comment: string;
  items_count: number;
  /** ISO moment of the import. */
  uploaded_at: string;
  status: PriceStatus;
}

/** Where an offer comes from: a country (ISO code) or a category the supplier marks with an emoji. */
export type OfferPlace =
  | { kind: "country"; code: string }
  | { kind: "category"; category: "audio" | "glasses" | "watch" | "mouse" | "pen" | "other"; emoji: string };

/** One supplier's price for a product: the unit of comparison across countries and categories. */
export interface PriceOffer {
  id: string;
  /** Rubles, whole. */
  price: number;
  place: OfferPlace | null;
  stock: number | null;
  sku: string | null;
}

/** A product from a price list, with every offer the file had for it. */
export interface PriceProduct {
  id: string;
  name: string;
  brand: string;
  storage: string | null;
  offers: PriceOffer[];
}

/** One file picked for import, before it becomes a `PriceList`. */
export interface ImportEntry {
  key: string;
  name: string;
  size: number;
  /** The picked file itself; the upload sends its bytes to the bucket. */
  file: File;
  comment: string;
}

// Что читает импорт прайсов: таблицы Excel и OpenDocument, CSV и текст, HTML из 1С, PDF и документы,
// выгрузка 1С в CommerceML — один XML или ZIP с import.xml и offers.xml.
export const PRICE_FILE_EXTENSIONS = [
  ".xlsx",
  ".xlsm",
  ".xlsb",
  ".xls",
  ".ods",
  ".csv",
  ".tsv",
  ".txt",
  ".html",
  ".htm",
  ".pdf",
  ".docx",
  ".rtf",
  ".xml",
  ".zip",
] as const;

/** Значение `accept` у поля выбора файла прайса. */
export const PRICE_FILE_ACCEPT = PRICE_FILE_EXTENSIONS.join(",");

export function isPriceFile(name: string): boolean {
  const lower = name.toLocaleLowerCase();
  return PRICE_FILE_EXTENSIONS.some((extension) => lower.endsWith(extension));
}
