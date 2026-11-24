"use client";

import { useEffect } from "react";

import { connectGlobalCalls } from "../model/global-calls";
import { CallOverlay } from "./call-overlay";

/** Keeps call signalling alive on every cabinet page, so a call rings outside Messages too. */
export function GlobalCalls() {
  useEffect(() => connectGlobalCalls(), []);
  return <CallOverlay />;
}
