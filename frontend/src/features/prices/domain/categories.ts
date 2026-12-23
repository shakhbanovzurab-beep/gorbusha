/** What a product is, derived from its name and brand — the suppliers never state it in a column of its own. */
export type ProductCategory =
  | "phones"
  | "laptops"
  | "wearables"
  | "tablets"
  | "glasses"
  | "audio"
  | "desktops"
  | "accessories"
  | "vr"
  | "smartHome";

const includes = (text: string, words: readonly string[]) => words.some((word) => text.includes(word));

/** The catalogue stores snake_case category codes; the cabinet names them in camelCase. */
const FROM_CODE: Record<string, ProductCategory> = { smart_home: "smartHome" };
const TO_CODE: Partial<Record<ProductCategory, string>> = { smartHome: "smart_home" };

export function productCategoryOf(value: string): ProductCategory {
  return FROM_CODE[value] ?? (value as ProductCategory);
}

export function catalogCategoryCode(category: ProductCategory): string {
  return TO_CODE[category] ?? category;
}
