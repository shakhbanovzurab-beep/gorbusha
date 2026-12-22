// Каждый экран кабинета на телефоне, планшете и десктопе в настоящем браузере; на запросы API отвечает сама проверка.
// Экран проходит, если не прокручивается вбок, ничего не прячет за краем, не заставляет iOS увеличивать страницу и
// открылся без ошибки. Затем на телефоне открываются меню, диалоги, шторки и переписка — с вырезами экрана, как в
// установленном приложении. Нужен запущенный кабинет без моков:
// npm run build -- --mode api && npm run preview, затем npm run test:e2e:responsive -- --base http://localhost:3000
// --only <regexp> выбирает экраны, --theme dark, --out <папка> сохраняет снимки.
import { chromium } from "playwright-core";

import { answerApi } from "./responsive-smoke/api.mjs";
import { probe } from "./responsive-smoke/probe.mjs";
import { SCREENS } from "./responsive-smoke/screens.mjs";
import { STEPS } from "./responsive-smoke/steps.mjs";
import { join } from "node:path";
import { parseArgs } from "node:util";

const { values } = parseArgs({
  options: {
    base: { type: "string", default: "http://localhost:3000" },
    only: { type: "string", default: "" },
    theme: { type: "string", default: "light" },
    out: { type: "string" },
  },
});
const ONLY = new RegExp(values.only);
const PHONE = { width: 390, height: 844 };
const SIZES = [
  { width: 320, height: 640 },
  PHONE,
  { width: 844, height: 390 },
  { width: 768, height: 1024 },
  { width: 1024, height: 768 },
  { width: 1440, height: 900 },
];
const TABS = 6;
// Вырез и полоса жестов iPhone: в обычном браузере env(safe-area-inset-*) равен нулю.
const NOTCH = ":root{--safe-top:47px!important;--safe-bottom:34px!important}";
const QUIET = "[data-sonner-toaster]{display:none!important}";

const failures = [];
let checks = 0;
const expect = (ok, what) => {
  checks += 1;
  if (!ok) failures.push(what);
};

const shot = (page, name) =>
  values.out
    ? page.screenshot({ path: join(values.out, `${name.replaceAll(/[^\w-]+/g, "_")}.png`), timeout: 20_000 })
    : null;

async function check(page, where) {
  let found = await page.evaluate(probe);
  // Графики перерисовываются по ResizeObserver и на занятой машине отстают: находка должна повториться.
  if (found.sideways > 0 || found.clipped.length > 0 || found.zooming.length > 0) {
    await page.waitForTimeout(700);
    found = await page.evaluate(probe);
  }
  expect(found.sideways <= 0, `${where}: прокрутка вбок на ${found.sideways}px`);
  expect(found.clipped.length === 0, `${where}: за краем ${found.clipped.join("; ")}`);
  if (page.viewportSize().width < 1024)
    expect(found.zooming.length === 0, `${where}: поля мельче 16px ${found.zooming.join("; ")}`);
  await shot(page, where);
}

async function open(context, path) {
  const page = await context.newPage();
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", (error) => errors.push(String(error)));
  await page.goto(new URL(path, values.base).href, { timeout: 20_000 });
  // Живые каналы не закрываются, поэтому тишины в сети можно и не дождаться.
  await page.waitForLoadState("networkidle", { timeout: 5000 }).catch(() => null);
  await page.addStyleTag({ content: QUIET });
  await page.waitForTimeout(250);
  return { page, errors };
}

async function screen(context, path) {
  const { page, errors } = await open(context, path);
  for (const size of SIZES) {
    await page.setViewportSize(size);
    await page.waitForTimeout(200);
    await check(page, `${path} ${size.width}`);
  }
  expect(errors.length === 0, `${path}: ${errors[0]}`);
  expect((await page.getByText("Страница не загрузилась").count()) === 0, `${path}: страница ошибки`);
  await page.close();
}

async function step(context, [, name, path, act]) {
  const { page, errors } = await open(context, path);
  try {
    await page.addStyleTag({ content: NOTCH });
    await act(page);
    await page.waitForTimeout(600);
    await check(page, `open ${name}`);
    expect(errors.length === 0, `open ${name}: ${errors[0]}`);
  } catch (error) {
    expect(false, `open ${name}: ${String(error).split("\n")[0]}`);
  }
  await page.close();
}

const browser = await chromium.launch();
try {
  const contexts = {};
  for (const role of Object.keys(SCREENS)) {
    const context = await browser.newContext({
      viewport: PHONE,
      hasTouch: true,
      isMobile: true,
      locale: "ru-RU",
      colorScheme: values.theme,
      serviceWorkers: "block",
    });
    await answerApi(context, { role, theme: values.theme });
    contexts[role] = context;
  }
  const screens = Object.entries(SCREENS).flatMap(([role, paths]) =>
    paths.filter((path) => ONLY.test(path)).map((path) => () => screen(contexts[role], path)),
  );
  const steps = STEPS.filter(([, name]) => ONLY.test(`open ${name}`));
  const queue = [...screens, ...steps.map((item) => () => step(contexts[item[0]], item))];
  const work = async () => {
    for (let task = queue.shift(); task; task = queue.shift()) await task();
  };
  await Promise.all(Array.from({ length: TABS }, work));
} finally {
  await browser.close();
}

for (const failure of failures) console.error(`✗ ${failure}`);
console.log(`${checks - failures.length}/${checks} responsive checks passed`);
if (failures.length > 0) process.exit(1);
