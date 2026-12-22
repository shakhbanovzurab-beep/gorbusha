import { describe, expect, expectTypeOf, it } from "vitest";

import type { components } from "@/lib/api/generated/schema";

import { APPEARANCE_DEFAULTS, applyPatch, mergePatches, parseStoredAppearance } from "./appearance";
import {
  type ADMIN_SECTIONS,
  PHONE_TABS_DEFAULT,
  parsePhoneTabs,
  placeSection,
  type STORE_SECTIONS,
  type SUPPLIER_SECTIONS,
  tabsPatch,
} from "./phone-tabs";

type Schemas = components["schemas"];

const BAR = ["dashboard", "products", "orders", "suppliers", "messages"];

describe("phone tabs", () => {
  it("lists exactly the sections of the API contract", () => {
    expectTypeOf<(typeof SUPPLIER_SECTIONS)[number]>().toEqualTypeOf<Schemas["SupplierSection"]>();
    expectTypeOf<(typeof STORE_SECTIONS)[number]>().toEqualTypeOf<Schemas["StoreSection"]>();
    expectTypeOf<(typeof ADMIN_SECTIONS)[number]>().toEqualTypeOf<Schemas["AdminSection"]>();
  });

  it("changes one panel and keeps the others", () => {
    const patch = { phone_tabs: tabsPatch("store", ["sales", "dashboard"]) };

    expect(applyPatch(APPEARANCE_DEFAULTS, patch).phone_tabs).toEqual({
      ...PHONE_TABS_DEFAULT,
      store: ["sales", "dashboard"],
    });
    expect(mergePatches(patch, { phone_tabs: tabsPatch("admin", ["users"]) }).phone_tabs).toEqual({
      store: ["sales", "dashboard"],
      admin: ["users"],
    });
  });

  it("puts a section on a place and swaps one already on the bar", () => {
    expect(placeSection(BAR, BAR, 1, "sales")).toEqual(["dashboard", "sales", "orders", "suppliers", "messages"]);
    expect(placeSection(BAR, BAR, 0, "messages")).toEqual(["messages", "products", "orders", "suppliers", "dashboard"]);
    expect(placeSection(BAR, BAR, 2, "orders")).toEqual(BAR);
  });

  it("fills a free place and gives up a hidden section only when the bar is full", () => {
    expect(placeSection(["dashboard", "mail"], ["dashboard"], 1, "sales")).toEqual(["dashboard", "mail", "sales"]);
    expect(
      placeSection(
        ["dashboard", "mail", "products", "orders", "messages"],
        ["dashboard", "products", "orders", "messages"],
        4,
        "sales",
      ),
    ).toEqual(["dashboard", "products", "orders", "messages", "sales"]);
  });

  it("falls back to the usual bar when the cache has none or a broken one", () => {
    const broken = [undefined, null, [], ["sales", "sales"], ["casino"], [...BAR, "sales"], "sales"];
    for (const store of broken) expect(parsePhoneTabs({ store }).store).toEqual(PHONE_TABS_DEFAULT.store);
    expect(parsePhoneTabs({ store: ["sales"] }).store).toEqual(["sales"]);
  });

  it("reads a cache written before the bar could be changed", () => {
    const { phone_tabs: _phoneTabs, ...before } = APPEARANCE_DEFAULTS;

    expect(parseStoredAppearance({ appearance: before, revision: 4 })).toEqual({
      appearance: APPEARANCE_DEFAULTS,
      revision: 4,
    });
  });
});
