import { useEffect, useRef } from "react";

/** Re-reads a screen's data when the window or tab becomes active again. */
export function useRefreshOnFocus(refresh: () => void) {
  const current = useRef(refresh);

  useEffect(() => {
    current.current = refresh;
  }, [refresh]);

  useEffect(() => {
    const run = () => {
      if (document.visibilityState === "visible") current.current();
    };
    window.addEventListener("focus", run);
    document.addEventListener("visibilitychange", run);
    return () => {
      window.removeEventListener("focus", run);
      document.removeEventListener("visibilitychange", run);
    };
  }, []);
}
