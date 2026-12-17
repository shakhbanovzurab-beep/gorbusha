import { useEffect, useRef } from "react";

/** Re-reads a screen's data when the window or tab becomes active again. */
export function useRefreshOnFocus(refresh: () => void) {
  const current = useRef(refresh);

  useEffect(() => {
    current.current = refresh;
  }, [refresh]);

  useEffect(() => {
    let last = 0;
    const run = () => {
      if (document.visibilityState !== "visible") return;
      const now = Date.now();
      if (now - last < 250) return;
      last = now;
      current.current();
    };
    window.addEventListener("focus", run);
    document.addEventListener("visibilitychange", run);
    return () => {
      window.removeEventListener("focus", run);
      document.removeEventListener("visibilitychange", run);
    };
  }, []);
}
