"use client";

import { PushRuntime } from "@/features/notifications/ui/push-runtime";
import { PwaRuntime } from "@/features/pwa/ui/pwa-runtime";

/** PWA update toast and push notifications bridge, loaded after the first paint. */
export function AppRuntime() {
  return (
    <>
      <PwaRuntime />
      <PushRuntime />
    </>
  );
}
