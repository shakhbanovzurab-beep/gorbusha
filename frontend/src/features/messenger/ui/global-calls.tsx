import { lazy, Suspense, useEffect, useState } from "react";

import { usePathname } from "@/lib/navigation";

// Звонки нужны на каждой странице, но не для её первого показа: весь их код — отдельный чанк.
const loadCallCenter = () => import("./call-center");
const CallCenter = lazy(() => loadCallCenter().then((module) => ({ default: module.CallCenter })));
const IDLE_WITHIN_MS = 2_000;

/** Whether this document is embedded by the cabinet itself (the dashboard's mail preview). */
function embedded(): boolean {
  return typeof window !== "undefined" && window.self !== window.top;
}

function whenIdle(run: () => void): () => void {
  if (typeof window.requestIdleCallback !== "function") {
    const timer = window.setTimeout(run, IDLE_WITHIN_MS);
    return () => window.clearTimeout(timer);
  }
  const handle = window.requestIdleCallback(run, { timeout: IDLE_WITHIN_MS });
  return () => window.cancelIdleCallback(handle);
}

/**
 * Keeps calls alive on every page of the two cabinets. The mail preview embeds `/app/inbox` in an iframe; that
 * copy must not open a second socket or a second call banner next to the one the parent page already shows.
 */
export function GlobalCalls() {
  const portal = usePathname().split("/")[1];
  const [ready, setReady] = useState(false);
  useEffect(() => whenIdle(() => setReady(true)), []);
  if (!ready || embedded() || (portal !== "app" && portal !== "store")) return null;
  return (
    <Suspense fallback={null}>
      {/* Другой портал — другой аккаунт и другой сокет. */}
      <CallCenter key={portal} />
    </Suspense>
  );
}
