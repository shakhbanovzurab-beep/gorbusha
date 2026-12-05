"use client";

import { useSyncExternalStore } from "react";

import {
  ALL_MODULES_ENABLED,
  type ModuleKey,
  type ModulePanel,
  type ModuleToggles,
  readModules,
  writeModules,
} from "../domain/modules";

const listeners = new Set<() => void>();
const cache = new Map<ModulePanel, ModuleToggles>();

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

/** Flip one module; the choice is kept in this browser and applies at once. */
export function setModuleEnabled(panel: ModulePanel, key: ModuleKey, enabled: boolean): void {
  const next = { ...snapshot(panel), [key]: enabled };
  cache.set(panel, next);
  writeModules(panel, next);
  emit();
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
