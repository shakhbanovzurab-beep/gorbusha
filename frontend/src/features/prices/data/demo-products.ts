import type { PriceProduct } from "../domain/contracts";
import poolJson from "./products/pool.json";
import predzakazJson from "./products/predzakaz.json";
import stockJson from "./products/stock.json";
import technoJson from "./products/techno.json";

/**
 * Demo products taken from the owner's real price lists: the tabular Apple list, the single-column
 * pre-order list, and the one-line stock list. Shapes differ on purpose; JSON keeps the data out of the
 * two-hundred-line source limit.
 */
export const DEMO_PRODUCTS: Record<string, PriceProduct[]> = {
  "price-techno-nov": technoJson as PriceProduct[],
  "price-smirnov-predzakaz": predzakazJson as PriceProduct[],
  "price-global-stock": stockJson as PriceProduct[],
};

/** A pool for imported files: the demo parser fills a new price list with a handful of these. */
export const DEMO_PRODUCT_POOL = poolJson as PriceProduct[];
