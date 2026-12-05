"use client";

import { useEffect, useRef } from "react";

/** How often a live screen asks the API for new rows while the tab is visible. */
export const LIVE_REFRESH_MS = 5_000;

/**
 * Refreshes a screen on its own: every few seconds while the tab is visible, never twice at once, and never in
 * the background. Focus and visibility changes stay the job of `useRefreshOnFocus`, so a returning tab is
 * up to date before the next tick.
 */
export function useLiveRefresh(refresh: () => Promise<unknown> | void, intervalMs = LIVE_REFRESH_MS) {
  const current = useRef(refresh);
  const running = useRef(false);

  useEffect(() => {
    current.current = refresh;
  }, [refresh]);

  useEffect(() => {
    let stopped = false;
    const tick = () => {
      if (stopped || running.current || document.visibilityState !== "visible") return;
      running.current = true;
      void Promise.resolve(current.current())
        .catch(() => {
          // The screen keeps its data and words a failure itself; a silent tick must not break the timer.
        })
        .finally(() => {
          running.current = false;
        });
    };
    const timer = window.setInterval(tick, intervalMs);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [intervalMs]);
}
