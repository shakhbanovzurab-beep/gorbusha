import { join } from "node:path";

const barTitles = (page) =>
  page.locator('[data-slot="panel-tabs"] a').evaluateAll((tabs) => tabs.map((tab) => tab.innerText.trim()));

/** The phone's bottom bar edited from Settings › Appearance: replace, swap, remove, add, reload, defaults. */
export async function checkPhoneBar({ page, base, server, expect, out }) {
  const shot = (name) => (out ? page.screenshot({ path: join(out, `phone-bar-${name}.png`) }) : null);
  const shows = async (titles, what) => {
    await page.waitForTimeout(300);
    const found = await barTitles(page);
    expect(found.join() === titles.join(), `${what}: the bar shows ${found.join(", ")}`);
  };
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(new URL("/store/dashboard", base).href);
  await page.locator('[data-slot="panel-tabs"]').waitFor({ timeout: 60_000 });
  await shows(["Дашборд", "Каталог", "Закупки", "Продажи", "Сообщения"], "defaults");

  await page.getByRole("button", { name: "Меню", exact: true }).click();
  await page.waitForTimeout(400);
  await page.locator("[data-slot=sidebar-footer] button").last().click();
  await page.getByRole("menuitem", { name: "Настройки" }).click();
  const dialog = page.getByRole("dialog", { name: "Настройки" });
  await dialog.getByRole("button", { name: "Внешний вид" }).click();
  const editor = dialog.locator('[data-slot="phone-bar-settings"]');
  await editor.scrollIntoViewIfNeeded();
  await shot("editor");

  const choose = async (slot, role, name) => {
    await editor.getByRole("button").nth(slot).click();
    await page.getByRole("menu").waitFor();
    await page.waitForTimeout(200);
    if (slot === 1 && name === "Поставщики") await shot("menu");
    await page.getByRole(role, { name }).click();
    await page.getByRole("menu").waitFor({ state: "detached" });
  };
  await choose(1, "menuitemradio", "Поставщики");
  await shows(["Дашборд", "Поставщики", "Закупки", "Продажи", "Сообщения"], "replaced");
  await choose(0, "menuitemradio", "Сообщения");
  await shows(["Сообщения", "Поставщики", "Закупки", "Продажи", "Дашборд"], "swapped");
  await choose(2, "menuitem", "Убрать с панели");
  await shows(["Сообщения", "Поставщики", "Продажи", "Дашборд"], "removed");
  await shot("free-place");
  await choose(4, "menuitemradio", "Мои товары");
  await shows(["Сообщения", "Поставщики", "Продажи", "Дашборд", "Мои товары"], "added");

  await page.waitForTimeout(700);
  const saved = server.appearance.phone_tabs;
  expect(saved.store?.join() === "messages,suppliers,sales,dashboard,my-products", `saved: ${JSON.stringify(saved)}`);
  expect(saved.supplier?.length === 5, "the supplier's bar changed with the store's");
  await page.reload();
  await page.locator('[data-slot="panel-tabs"]').waitFor({ timeout: 60_000 });
  await shows(["Сообщения", "Поставщики", "Продажи", "Дашборд", "Мои товары"], "after a reload");
  await shot("result");
}
