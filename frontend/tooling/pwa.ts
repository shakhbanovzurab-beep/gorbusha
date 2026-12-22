import { nodeResolve } from "@rollup/plugin-node-resolve";
import { rollup } from "rollup";
import type { Plugin, ResolvedConfig } from "vite";
import { getManifest } from "workbox-build";

import { resolve } from "node:path";

/**
 * Файлы оболочки и иконки, которые service worker кладёт в precache при сборке. Заставок iOS здесь нет: система
 * берёт их сама при установке на экран «Домой», и каждому телефону нужна одна из пятнадцати.
 */
export const PRECACHE_PATTERNS = [
  "index.html",
  "offline.html",
  "offline.css",
  "offline.js",
  "manifest.webmanifest",
  "favicon.ico",
  "icon-*.png",
  "icon.svg",
  "apple-touch-icon.png",
  "badge-72.png",
  "assets/index-*.js",
  "assets/index-*.css",
];

/** Вставляет precache-манифест Workbox и заменяет проверку NODE_ENV в рантайме Workbox. */
function workboxSource(swSrc: string, entries: unknown): Parameters<typeof rollup>[0]["plugins"] {
  return [
    {
      name: "gorbusha:inject-precache",
      transform(code, id) {
        if (id !== swSrc) return null;
        return code.replace("self.__WB_MANIFEST", JSON.stringify(entries));
      },
    },
    {
      name: "gorbusha:workbox-production",
      transform(code, id) {
        if (!id.includes("node_modules")) return null;
        return code.replaceAll("process.env.NODE_ENV", '"production"');
      },
    },
    nodeResolve({ browser: true, extensions: [".js"] }),
  ];
}

/**
 * Собирает service worker Workbox после `vite build` и отдаёт заголовок
 * Service-Worker-Allowed: / для `/app/sw.js` в preview, чтобы область действия была всем кабинетом.
 */
export function pwa(): Plugin {
  let config: ResolvedConfig;
  return {
    name: "gorbusha:pwa",
    configResolved(resolved) {
      config = resolved;
    },
    configurePreviewServer(server) {
      server.middlewares.use((request, response, next) => {
        const pathname = new URL(request.url ?? "/", "http://localhost").pathname;
        if (pathname === `${config.base}sw.js`) {
          response.setHeader("Service-Worker-Allowed", "/");
          response.setHeader("Cache-Control", "no-cache");
        }
        next();
      });
    },
    async closeBundle() {
      if (config.command !== "build") return;
      const dist = resolve(config.root, "dist");
      const manifest = await getManifest({
        globDirectory: dist,
        globPatterns: PRECACHE_PATTERNS,
        globIgnores: ["sw.js", "csp-hashes.json"],
        modifyURLPrefix: { "": "/app/" },
        dontCacheBustURLsMatching: /^assets\/.+-[\w-]+\.(?:js|css)$/,
      });
      if (manifest.count === 0) throw new Error("PWA precache manifest is empty");
      if (manifest.warnings.length > 0) {
        throw new Error(`PWA precache warnings: ${manifest.warnings.join("; ")}`);
      }
      const swSrc = resolve(config.root, "src/pwa/service-worker.js");
      const bundle = await rollup({
        input: swSrc,
        plugins: workboxSource(swSrc, manifest.manifestEntries),
        onwarn(warning, warn) {
          if (warning.code === "THIS_IS_UNDEFINED") return;
          warn(warning);
        },
      });
      try {
        await bundle.write({ file: resolve(dist, "sw.js"), format: "iife", sourcemap: false });
      } finally {
        await bundle.close();
      }
    },
  };
}
