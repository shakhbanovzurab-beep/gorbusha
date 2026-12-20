"use client";

import { useSyncExternalStore } from "react";

import { pwaSnapshot, subscribePwa } from "../model/pwa-store";

/** The tab's PWA state: installability, update and connection. */
export function usePwa() {
  return useSyncExternalStore(subscribePwa, pwaSnapshot, pwaSnapshot);
}
