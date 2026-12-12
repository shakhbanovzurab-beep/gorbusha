"use client";

import { lazy, Suspense, useEffect } from "react";

import { useCallStore } from "../model/call";
import { connectGlobalCalls } from "../model/global-calls";

// Поверхность звонка нужна, только когда звонок есть: её чанк не входит в стартовый JS кабинета.
const loadCallOverlay = () => import("./call-overlay");
const CallOverlay = lazy(() => loadCallOverlay().then((module) => ({ default: module.CallOverlay })));

/** Whether this document is embedded by the cabinet itself (the dashboard's mail preview). */
function embedded(): boolean {
  return typeof window !== "undefined" && window.self !== window.top;
}

/** Подтягивает поверхность звонка, когда браузер свободен, чтобы первый звонок не ждал сети. */
function preloadCallOverlay(): () => void {
  if (typeof window.requestIdleCallback !== "function") {
    const timer = window.setTimeout(() => void loadCallOverlay(), 2_000);
    return () => window.clearTimeout(timer);
  }
  const handle = window.requestIdleCallback(() => void loadCallOverlay());
  return () => window.cancelIdleCallback(handle);
}

/**
 * Keeps call signalling alive on every signed-in page and renders the call surface while a call
 * exists. The mail preview embeds `/app/inbox` in an iframe; that copy must not open a second
 * socket or a second call banner next to the one the parent page already shows.
 */
export function GlobalCalls() {
  const isEmbedded = embedded();
  const calling = useCallStore((state) => state.status !== "idle");
  useEffect(() => {
    if (isEmbedded) return;
    const disconnect = connectGlobalCalls();
    const cancelPreload = preloadCallOverlay();
    return () => {
      cancelPreload();
      disconnect();
    };
  }, [isEmbedded]);
  if (isEmbedded || !calling) return null;
  return (
    <Suspense fallback={null}>
      <CallOverlay />
    </Suspense>
  );
}
