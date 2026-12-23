"use client";

import { useEffect, useState } from "react";

/** Значение, которое успокоилось: меняется, когда ввод молчит `delayMs`, — для запросов к серверу по мере набора. */
export function useDebouncedValue<T>(value: T, delayMs = 250): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), delayMs);
    return () => clearTimeout(timer);
  }, [value, delayMs]);
  return settled;
}
