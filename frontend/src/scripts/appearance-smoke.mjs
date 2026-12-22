// Settings › Appearance in a real browser, with the API answered by the test: streamer mode hides numbers from the
// first frame, survives a reload and the move between /app and /store, hides titles and copied digits, and the
// sizes, motion and defaults apply at once; the phone's bottom bar is edited in place and survives a reload. Needs a running cabinet without mocks, which would answer the API first:
// npm run build -- --mode api && npm run preview, then npm run test:e2e:appearance -- --base http://localhost:3000
import { chromium } from "playwright-core";

import { mockApi } from "./appearance-smoke/api.mjs";
import { checkMasking, checkSettings } from "./appearance-smoke/checks.mjs";
import { checkPhoneBar } from "./appearance-smoke/phone-bar.mjs";
import { parseArgs } from "node:util";

const { values } = parseArgs({ options: { base: { type: "string" }, out: { type: "string" } } });
const BASE = new URL(values.base ?? "http://localhost:3000");

const failures = [];
let checks = 0;
const expect = (ok, what) => {
  checks += 1;
  if (!ok) failures.push(what);
};

const browser = await chromium.launch();
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "ru-RU" });
  const server = await mockApi(context, { streamer_mode: true });
  // Каждый кадр до готовности страницы: числа не должны быть видны открытыми ни в одном из них.
  await context.addInitScript(() => {
    window.__appearanceFrames = [];
    const record = () => {
      window.__appearanceFrames.push(document.documentElement.getAttribute("data-streamer"));
      if (window.__appearanceFrames.length < 600) requestAnimationFrame(record);
    };
    requestAnimationFrame(record);
  });
  const page = await context.newPage();
  await checkMasking({ page, base: BASE, server, expect });
  await checkSettings({ page, base: BASE, server, expect, out: values.out ?? null });
  await checkPhoneBar({ page, base: BASE, server, expect, out: values.out ?? null });
  await context.close();
} finally {
  await browser.close();
}

for (const failure of failures) console.error(`✗ ${failure}`);
console.log(`${checks - failures.length}/${checks} appearance checks passed`);
if (failures.length > 0) process.exit(1);
