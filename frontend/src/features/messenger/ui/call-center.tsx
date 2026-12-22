import { useEffect } from "react";

import { useCallStore } from "../model/call-state";
import { connectGlobalCalls } from "../model/global-calls";
import { CallOverlay } from "./call-overlay";
import { useCallIntent } from "./use-call-intent";

/** Сигнализация звонков аккаунта и поверхность звонка, пока он есть. */
export function CallCenter() {
  const calling = useCallStore((state) => state.status !== "idle");
  useEffect(connectGlobalCalls, []);
  useCallIntent();
  return calling ? <CallOverlay /> : null;
}
