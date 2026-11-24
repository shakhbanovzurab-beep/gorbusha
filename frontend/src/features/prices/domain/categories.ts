import type { PriceProduct } from "./contracts";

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

/**
 * The rules follow the owner's three price lists: brand sheets (Samsung, Xiaomi, Lenovo…) name models
 * without repeating the brand, Apple's lines are recognizable by their first word, and Meta mixes VR
 * headsets with Ray-Ban glasses. Order matters: "Galaxy Buds" is audio, not a phone.
 */
export function categoryOf(product: PriceProduct): ProductCategory {
  const name = product.name.toLocaleLowerCase();
  const brand = product.brand;

  if (brand === "Whoop") return "wearables";
  if (name.includes("quest")) return "vr";
  if (brand === "Meta") return "glasses";
  if (includes(name, ["airpods", "buds", "headphone", "speaker", "homepod"])) return "audio";
  if (includes(name, ["watch", "band", "fitbit", "series", "galaxy fit"])) return "wearables";
  if (includes(name, ["ipad", "idea tab", "tab ", "tablet", "matepad"])) return "tablets";
  if (brand === "Lenovo" || brand === "HP") return "laptops";
  if (includes(name, ["macbook", "omnibook", "ideapad", "legion", "notebook", "laptop"])) return "laptops";
  if (name.startsWith("mac ") || includes(name, ["mac mini", "mac studio", "imac", "desktop"])) return "desktops";
  if (includes(name, ["air fryer", "fryer", "smart home", "vacuum", "purifier"])) return "smartHome";
  if (brand === "Apple") return name.startsWith("iphone") ? "phones" : "accessories";
  if (["Samsung", "Honor", "OnePlus", "Xiaomi", "Google"].includes(brand)) return "phones";
  return "accessories";
}
