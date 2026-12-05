"use client";

import { useSyncExternalStore } from "react";

import { toolsApi } from "../api/tools-api";
import {
  ALL_MODULES_ENABLED,
  type ModuleKey,
  type ModulePanel,
  type ModuleToggles,
  normalizeModules,
  readModules,
  writeModules,
} from "../domain/modules";

const listeners = new Set<() => void>();
const cache = new Map<ModulePanel, ModuleToggles>();
const loading = new Map<ModulePanel, Promise<void>>();
const loaded = new Set<ModulePanel>();

function snapshot(panel: ModulePanel): ModuleToggles {
  const found = cache.get(panel);
  if (found !== undefined) return found;
  const loaded = readModules(panel);
  cache.set(panel, loaded);
  return loaded;
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function emit(): void {
  for (const listener of listeners) listener();
}

/** A panel's module toggles, shared by the settings dialog, the sidebar and the route guards. */
export function useModules(panel: ModulePanel): ModuleToggles {
  return useSyncExternalStore(
    subscribe,
    () => snapshot(panel),
    () => ALL_MODULES_ENABLED,
  );
}

/** Load the account's choice once per panel; the server wins over this browser's old copy. */
export async function ensureToolModules(panel: ModulePanel): Promise<void> {
  if (loaded.has(panel)) return;
  const running = loading.get(panel);
  if (running !== undefined) return running;
  const request = toolsApi
    .get(panel)
    .then((answer) => {
      const next = normalizeModules(answer.modules);
      cache.set(panel, next);
      writeModules(panel, next);
      loaded.add(panel);
      emit();
    })
    .catch(() => {
      // Signed out or offline: the browser's last copy stays usable.
    })
    .finally(() => loading.delete(panel));
  loading.set(panel, request);
  return request;
}

/** Flip one module: at once here, then on the account so every device follows. */
export function setModuleEnabled(panel: ModulePanel, key: ModuleKey, enabled: boolean): void {
  const next = { ...snapshot(panel), [key]: enabled };
  cache.set(panel, next);
  writeModules(panel, next);
  emit();
  void toolsApi.save(panel, next).catch(() => undefined);
}

/** The route guards and the sidebar read the same value without a hook. */
export function isModuleEnabled(panel: ModulePanel, key: ModuleKey): boolean {
  return snapshot(panel)[key];
}

// Another tab changed the choice: drop the cache and let every subscriber read it again.
if (typeof window !== "undefined") {
  window.addEventListener("storage", () => {
    cache.clear();
    emit();
  });
}
