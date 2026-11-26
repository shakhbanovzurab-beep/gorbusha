"use client";

import { useEffect } from "react";

import { connectGlobalCalls } from "../model/global-calls";
import { CallOverlay } from "./call-overlay";

/** Whether this document is embedded by the cabinet itself (the dashboard's mail preview). */
function embedded(): boolean {
  return typeof window !== "undefined" && window.self !== window.top;
}

/**
 * Keeps call signalling alive on every signed-in page and renders the call surface.
 * The mail preview embeds `/app/inbox` in an iframe; that copy must not open a second
 * socket or a second call banner next to the one the parent page already shows.
 */
export function GlobalCalls() {
  const isEmbedded = embedded();
  useEffect(() => {
    if (isEmbedded) return;
    return connectGlobalCalls();
  }, [isEmbedded]);
  if (isEmbedded) return null;
  return <CallOverlay />;
}
