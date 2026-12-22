import { describe, expect, it } from "vitest";

import {
  ADMIN_SECTIONS,
  PHONE_TABS_DEFAULT,
  STORE_SECTIONS,
  SUPPLIER_SECTIONS,
} from "@/features/preferences/domain/phone-tabs";

import { adminSidebarItems } from "./admin-navigation";
import { type NavGroup, type ShellT, sectionOf, userPanelItems } from "./navigation";
import { linksOf, phoneTabs } from "./panel-navigation";
import { storePanelItems } from "./store-navigation";

const sections = (groups: readonly NavGroup[]) => linksOf(groups).map((link) => sectionOf(link.url));
const supplierItems = userPanelItems(((key: string) => key) as ShellT);

describe("phone bar", () => {
  it("offers every section of the menu that the server can keep", () => {
    expect(sections(supplierItems).toSorted()).toEqual(SUPPLIER_SECTIONS.toSorted());
    expect(sections(storePanelItems).toSorted()).toEqual(STORE_SECTIONS.toSorted());
    expect(sections(adminSidebarItems).toSorted()).toEqual(ADMIN_SECTIONS.toSorted());
  });

  it("shows the chosen sections in the chosen order and skips the ones missing from the menu", () => {
    const withoutTools = storePanelItems.slice(0, 2);

    expect(phoneTabs(withoutTools, ["sales", "mail", "dashboard"]).map((link) => link.id)).toEqual([
      "store-sales",
      "store-dashboard",
    ]);
    expect(phoneTabs(storePanelItems, PHONE_TABS_DEFAULT.store).map((link) => link.title)).toEqual([
      "Дашборд",
      "Каталог",
      "Закупки",
      "Продажи",
      "Сообщения",
    ]);
  });
});
