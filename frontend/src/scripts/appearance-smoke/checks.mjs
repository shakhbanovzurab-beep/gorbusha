// The scenarios of the appearance smoke test; each takes the page, the base URL, the mock server and `expect`.
import { join } from "node:path";

const attr = (page, name) => page.evaluate((n) => document.documentElement.getAttribute(n), name);
const settle = (page, ms = 50) => page.waitForTimeout(ms);
/** Открыть страницу панели и дождаться её оболочки: сеть кабинета не затихает (сокеты, погода). */
async function open(page, url) {
  await page.goto(url, { waitUntil: "domcontentloaded", timeout: 120_000 });
  await page.locator('[data-slot="sidebar-inset"]').first().waitFor({ timeout: 60_000 });
  await settle(page, 300);
}
const SAMPLE = `
  <div id="sample" style="position:fixed;inset:auto 0 0 auto;z-index:9999;background:white;padding:8px">
    <p id="order">Заказ №12345 на 125 400 ₽ (+18.5%)</p>
    <span id="titled" title="Остаток 42 шт.">Склад</span>
    <div id="chart" data-slot="chart" style="width:80px;height:40px">chart</div>
  </div>`;

/** Hidden text: what the highlight covers, as strings. */
const highlighted = (page) =>
  page.evaluate(() => [...(CSS.highlights.get("streamer-sensitive") ?? [])].map((range) => range.toString()));

export async function checkMasking({ page, base, server, expect }) {
  server.delay = 400;
  await open(page, new URL("/app/dashboard", base).href);
  const frames = await page.evaluate(() => window.__appearanceFrames);
  expect(frames.length > 0 && !frames.includes(null), `first load: a frame without masking (${frames.join(",")})`);
  expect((await attr(page, "data-streamer")) === "on", "first load: streamer mode is not on after the answer");

  // Портал, добавленный после загрузки: числа скрыты в той же задаче, до отрисовки.
  const hidden = await page.evaluate((html) => {
    document.body.insertAdjacentHTML("beforeend", html);
    return [...(CSS.highlights.get("streamer-sensitive") ?? [])].length;
  }, SAMPLE);
  expect(hidden > 0, "a node added later is not masked before the next frame");
  const texts = await highlighted(page);
  expect(texts.includes("12345") && texts.includes("125 400 ₽") && texts.includes("+18.5%"), `masked: ${texts}`);
  expect(!texts.some((text) => text.includes("Заказ")), "plain words are masked too");
  const filter = await page.evaluate(() => getComputedStyle(document.getElementById("chart")).filter);
  expect(filter.includes("blur"), `a chart is not blurred (${filter})`);

  await page.hover("#titled");
  expect((await page.getAttribute("#titled", "title")) === null, "a title with digits stays while hovered");
  await page.mouse.move(5, 5);
  expect((await page.getAttribute("#titled", "title")) === "Остаток 42 шт.", "the title does not come back");

  await page.context().grantPermissions(["clipboard-read", "clipboard-write"], { origin: base.origin });
  const copied = await page.evaluate(async () => {
    const range = document.createRange();
    range.selectNodeContents(document.getElementById("order"));
    getSelection().removeAllRanges();
    getSelection().addRange(range);
    document.execCommand("copy");
    return navigator.clipboard.readText();
  });
  expect(!/\d/.test(copied) && copied.includes("Заказ"), `copied text shows digits: ${copied}`);

  server.delay = 0;
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.locator('[data-slot="sidebar-inset"]').first().waitFor({ timeout: 60_000 });
  const reloaded = await page.evaluate(() => window.__appearanceFrames);
  expect(reloaded[0] === "on", `reload: the first frame is not masked from the cache (${reloaded[0]})`);
  await open(page, new URL("/store/dashboard", base).href);
  expect((await attr(page, "data-streamer")) === "on", "/store: streamer mode is lost after the move from /app");
}

export async function checkSettings({ page, base, server, expect, out }) {
  await open(page, new URL("/app/dashboard", base).href);
  await page.getByRole("button", { name: "Режим стримера активен" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("heading", { name: "Внешний вид" }).waitFor();
  if (out) await page.screenshot({ path: join(out, "appearance-streamer.png") });

  server.patches.length = 0;
  const larger = dialog.getByRole("button", { name: "Больше" }).first();
  // Три шага подряд, как человек щёлкает стрелкой: сохранение должно уйти одним запросом.
  // Щелчки в самой странице, по 50 мс: щелчок Playwright под нагрузкой бывает дольше паузы сохранения.
  await larger.evaluate(async (button) => {
    const pause = () => new Promise((resolve) => setTimeout(resolve, 50));
    button.click();
    await pause();
    button.click();
    await pause();
    button.click();
  });
  const size = await page.evaluate(() => getComputedStyle(document.documentElement).fontSize);
  expect(size === `${(16 * 17) / 14}px` || size.startsWith("19.4"), `interface size 17 px is not applied (${size})`);
  await settle(page, 700);
  expect(server.patches.length === 1, `three steps sent ${JSON.stringify(server.patches)}`);
  expect(server.appearance.interface_font_size === 17, "the size is not saved");

  await dialog.getByRole("switch", { name: "Режим стримера" }).click();
  await settle(page);
  expect((await attr(page, "data-streamer")) === null, "streamer mode does not turn off");
  expect((await highlighted(page)).length === 0, "numbers stay masked after streamer mode is off");
  expect(server.appearance.streamer_mode === false, "streamer mode off is not saved at once");

  await dialog.getByRole("radio", { name: "+/−" }).click();
  await dialog.getByRole("radio", { name: "Тёмная" }).click();
  await dialog.getByRole("switch", { name: "Раздельные режимы светлой и тёмной тем" }).click();
  await settle(page);
  expect((await attr(page, "data-diff-markers")) === "signs", "diff markers are not applied");
  expect(await page.evaluate(() => document.documentElement.classList.contains("dark")), "the dark theme is not on");
  expect(await dialog.getByText("Тёмная тема").isVisible(), "the dark theme's own settings are not shown");
  if (out) await page.screenshot({ path: join(out, "appearance-dark.png") });

  await dialog.getByRole("button", { name: "Восстановить настройки по умолчанию" }).click();
  await settle(page, 300);
  expect(
    server.appearance.theme_mode === "light" && server.appearance.interface_font_size === 14,
    "defaults not saved",
  );
  expect((await attr(page, "data-diff-markers")) === "color", "defaults are not applied");
  await page.setViewportSize({ width: 390, height: 844 });
  if (out) await page.screenshot({ path: join(out, "appearance-mobile.png") });
}
