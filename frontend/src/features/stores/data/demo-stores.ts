import type { Store } from "../domain/store";
import { STORES_PART_ONE } from "./stores-part-1";
import { STORES_PART_TWO } from "./stores-part-2";

/** Every shop registered on the demo platform; two files keep the seed under the line limit. */
export const DEMO_STORES: Store[] = [...STORES_PART_ONE, ...STORES_PART_TWO];

/** The cities of the demo shops, for the city filter. */
export const STORE_CITIES = [...new Set(DEMO_STORES.map((store) => store.city))].sort((left, right) =>
  left.localeCompare(right, "ru"),
);
