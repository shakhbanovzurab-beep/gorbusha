import { useEffect, useRef } from "react";

import type { Panel } from "@/lib/panel";

import type { NavigationCounts } from "./navigation-counts";
import { playNotificationSound, unlockNotificationSound } from "./notification-sound";

/** Plays the cabinet chime when a counter grows; opening a section and reading it never rings. */
export function useNotificationSound(counts: NavigationCounts, panel: Panel, ready: boolean) {
  const previous = useRef<NavigationCounts | null>(null);
  const currentPanel = useRef(panel);

  useEffect(() => {
    const unlock = () => unlockNotificationSound();
    window.addEventListener("pointerdown", unlock, { once: true, passive: true });
    window.addEventListener("keydown", unlock, { once: true });
    return () => {
      window.removeEventListener("pointerdown", unlock);
      window.removeEventListener("keydown", unlock);
    };
  }, []);

  useEffect(() => {
    if (currentPanel.current !== panel) {
      currentPanel.current = panel;
      previous.current = counts;
      return;
    }
    if (!ready) return;
    if (previous.current === null) {
      previous.current = counts;
      return;
    }
    const before = previous.current;
    previous.current = counts;
    if (Object.entries(counts).some(([key, value]) => value > (before[key] ?? 0))) {
      playNotificationSound();
    }
  }, [counts, panel, ready]);
}
