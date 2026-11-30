"use client";

import { useState } from "react";

import type { CatalogMode } from "./catalog-toolbar";

const MODE_KEY = "catalog:mode";

/** The catalogue's view the person left it in; the table unless they chose the sheet. */
function readMode(): CatalogMode {
  try {
    return localStorage.getItem(MODE_KEY) === "excel" ? "excel" : "table";
  } catch {
    return "table";
  }
}

/** The table/sheet switch, remembered between visits. */
export function useCatalogMode() {
  const [mode, setMode] = useState<CatalogMode>(readMode);

  const changeMode = (next: CatalogMode) => {
    setMode(next);
    try {
      localStorage.setItem(MODE_KEY, next);
    } catch {
      // Приватный режим: вид просто не запомнится.
    }
  };

  return { mode, changeMode };
}
