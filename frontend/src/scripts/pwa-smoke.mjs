// E2E-проверка PWA в Chromium: манифест, регистрация service worker, precache, офлайн-страница
// и отсутствие приватных API в Cache Storage. Запуск после npm run build: npm run test:e2e:pwa
// (или против готового сервера: --base http://localhost:4173).

import { chromium } from "playwright-core";
import { preview } from "vite";

import { parseArgs } from "node:util";

const { values } = parseArgs({ options: { base: { type: "string" }, port: { type: "string" } } });
const started = values.base
  ? null
  : await preview({
      preview: { host: "127.0.0.1", port: Number(values.port ?? 4173), strictPort: true },
      logLevel: "silent",
    });
const BASE = new URL(values.base ?? started?.resolvedUrls?.local?.[0] ?? "http://127.0.0.1:4173");
const failures = [];
let checks = 0;
const expect = (ok, what) => {
  checks += 1;
  if (!ok) failures.push(what);
};

const browser = await chromium.launch();
try {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: "en-US" });
  const page = await context.newPage();
  await page.goto(new URL("/app/login", BASE).href, { waitUntil: "networkidle" });

  const manifest = await page.evaluate(async () => {
    const link = document.querySelector('link[rel="manifest"]');
    if (!link) return null;
    const response = await fetch(link.getAttribute("href"));
    if (!response.ok) return null;
    return response.json();
  });
  expect(manifest?.name === "Gorbusha", "manifest name");
  expect(manifest?.display === "standalone", "manifest standalone display");
  expect(manifest?.start_url === "/app/dashboard", "manifest start_url");
  expect(manifest?.scope === "/", "manifest scope");
  expect(
    manifest?.icons?.some((icon) => icon.sizes === "512x512" && icon.purpose === "maskable"),
    "maskable icon",
  );

  const worker = await page.evaluate(async () => {
    const registration = await navigator.serviceWorker.ready;
    if (!navigator.serviceWorker.controller) {
      await new Promise((resolve) =>
        navigator.serviceWorker.addEventListener("controllerchange", resolve, { once: true }),
      );
    }
    return {
      script: registration.active?.scriptURL ?? "",
      scope: new URL(registration.scope).pathname,
      controlled: navigator.serviceWorker.controller !== null,
      update: await registration.update().then(
        () => true,
        () => false,
      ),
    };
  });
  expect(worker.script.endsWith("/app/sw.js"), `service worker script is ${worker.script}`);
  expect(worker.scope === "/", `service worker scope is ${worker.scope}`);
  expect(worker.controlled, "service worker controls the page");
  expect(worker.update, "service worker update check resolves");

  const cacheNames = await page.evaluate(async () => {
    const names = [];
    for (const name of await caches.keys()) {
      const cache = await caches.open(name);
      names.push({ name, urls: (await cache.keys()).map((request) => new URL(request.url).pathname) });
    }
    return names;
  });
  const cached = cacheNames.flatMap((cache) => cache.urls);
  expect(cached.includes("/app/offline.html"), "offline page is precached");
  expect(
    cacheNames.some((cache) => cache.name.startsWith("workbox-precache")),
    "workbox precache exists",
  );

  await page.evaluate(() => fetch("/v1/health").catch(() => undefined));
  const privateCached = await page.evaluate(async () => {
    const paths = [];
    for (const name of await caches.keys()) {
      const cache = await caches.open(name);
      for (const request of await cache.keys()) paths.push(new URL(request.url).pathname);
    }
    return paths.some((path) => /^\/(?:v1|api|dl|rtc)(?:\/|$)/.test(path));
  });
  expect(!privateCached, "private API responses are never cached");

  await context.setOffline(true);
  await page.goto(new URL("/app/calendar", BASE).href, { waitUntil: "domcontentloaded" });
  const fallback = await page.evaluate(() => ({
    title: document.querySelector("[data-title]")?.textContent ?? "",
    retry: document.querySelector("[data-retry]") !== null,
  }));
  expect(fallback.title.length > 0 && fallback.retry, "offline fallback page is served");
  await context.setOffline(false);
  await page.waitForFunction(() => document.querySelector("#root") !== null, null, { timeout: 15_000 });
  expect(await page.locator("#root").count(), "coming online returns to the cabinet automatically");
  await context.close();
} finally {
  await browser.close();
  if (started) await started.httpServer.close();
}

for (const failure of failures) console.error(failure);
console.log(`PWA smoke: ${failures.length === 0 ? "passed" : `${failures.length} failure(s)`}, ${checks} checks.`);
process.exitCode = failures.length === 0 ? 0 : 1;
