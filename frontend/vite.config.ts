import babel from "@rolldown/plugin-babel";
import tailwindcss from "@tailwindcss/vite";
import react, { reactCompilerPreset } from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

import { boardFonts } from "./tooling/board-fonts";
import { bootScripts } from "./tooling/boot-script";
import { cabinetPaths } from "./tooling/cabinet-paths";
import { i18nCatalogues } from "./tooling/i18n-catalogues";
import { mermaidWithoutElk } from "./tooling/mermaid-without-elk";
import { messageTypes } from "./tooling/message-types";
import { mockWorker } from "./tooling/mock-worker";
import { pwa } from "./tooling/pwa";
import { fileURLToPath } from "node:url";

const path = (relative: string) => fileURLToPath(new URL(relative, import.meta.url));
// Режим `api` ходит в локальный бэкенд, а тот проверяет капчу секретом из корневого .env (ADR 0095). Если у кабинета
// нет своего VITE_TURNSTILE_SITE_KEY, публичный ключ сайта той же пары берётся оттуда же: иначе вход был бы закрыт.
const localSiteKey = (mode: string): string | undefined => {
  if (mode !== "api" || loadEnv(mode, path("."), "VITE_").VITE_TURNSTILE_SITE_KEY) return undefined;
  return loadEnv(mode, path(".."), "IDENTITY_TURNSTILE_").IDENTITY_TURNSTILE_SITE_KEY || undefined;
};
const siteKeyDefine = (mode: string) => {
  const key = localSiteKey(mode);
  return key ? { "import.meta.env.VITE_TURNSTILE_SITE_KEY": JSON.stringify(key) } : {};
};
const BOARD_EDITOR = /node_modules[\\/]@excalidraw[\\/]excalidraw[\\/]dist[\\/]prod[\\/]index\.js$/;

// Кабинет — статическое SPA под /app/ (ADR 0021). Режим `api` (npm run dev:api) ходит в локальный
// бэкенд вместо моков; адрес бэкенда — переменная окружения BACKEND_URL (по умолчанию localhost:8000).
export default defineConfig(({ mode }) => ({
  base: "/app/",
  define: siteKeyDefine(mode),
  plugins: [
    react(),
    babel({ presets: [reactCompilerPreset()] }),
    tailwindcss(),
    messageTypes(path("./src/i18n/messages/en")),
    i18nCatalogues(path("./src/i18n/messages")),
    bootScripts(),
    mockWorker(),
    cabinetPaths(),
    mermaidWithoutElk(),
    boardFonts(),
    pwa(),
  ],
  resolve: { alias: { "@": path("./src") } },
  server: {
    port: 3000,
    proxy:
      mode === "api"
        ? {
            // Сокеты (voice, messaging) — отдельный процесс `gorbusha ws`; билеты и HTTP — api.
            "^/v1/ws/(messaging|voice)$": {
              target: process.env.BACKEND_WS_URL ?? "http://localhost:8001",
              ws: true,
            },
            "^/v1/whiteboards/[^/]+/live$": {
              target: process.env.BACKEND_WS_URL ?? "http://localhost:8001",
              ws: true,
            },
            "/v1": { target: process.env.BACKEND_URL ?? "http://localhost:8000", ws: true },
            // Bulk-каталог (ADR 0089) живёт под своим префиксом; edge проксирует его так же.
            "/api/v2": { target: process.env.BACKEND_URL ?? "http://localhost:8000", ws: true },
            // Скачивания как через edge (FL-D9): /dl/… уходит в бакет тем же запросом.
            "^/dl/": {
              target: process.env.BUCKET_URL ?? "http://127.0.0.1:18333",
              changeOrigin: true,
              rewrite: (url) => url.replace(/^\/dl/, ""),
            },
          }
        : undefined,
  },
  preview: { port: 3000 },
  build: {
    target: "es2023",
    sourcemap: false,
    rolldownOptions: {
      output: {
        minify: { compress: { dropConsole: true } },
        // Иконки lucide, общие для многих страниц, — одним чанком, а не сотней запросов по 200 байт
        // (замер на /app/productivity: 147 файлов JS → 92, gzip 463 → 467 КБ). Иконка одной страницы едет с ней:
        // иначе каждая новая иконка растит начальный JS всех страниц (почта 2026-12-15: начальный 221 → 218 КБ).
        codeSplitting: { groups: [{ name: "icons", test: /node_modules[\\/]lucide-react[\\/]/, minShareCount: 2 }] },
        // Редактор доски (meetings A11b) — с постоянным именем, нарезка та же: его бюджет в tooling/check-dist.ts.
        chunkFileNames: (chunk) =>
          chunk.facadeModuleId && BOARD_EDITOR.test(chunk.facadeModuleId)
            ? "assets/board-editor-[hash].js"
            : "assets/[name]-[hash].js",
      },
    },
  },
  test: {
    include: ["src/**/*.test.ts", "tooling/**/*.test.ts"],
    environment: "node",
    testTimeout: 60_000,
  },
}));
