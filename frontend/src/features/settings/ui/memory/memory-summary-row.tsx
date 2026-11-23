"use client";

import { useState } from "react";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

import { useSettingsDialog } from "../../model/dialog-store";
import { SettingsRow } from "../settings-row";
import { MemorySummaryDialog } from "./memory-summary-dialog";

/** "Memory summary": the overview of what Leo knows, opened in its own dialog. */
export function MemorySummaryRow() {
  const t = useTranslations("settingsMemory");
  const words = useTranslations("settings");
  const [open, setOpen] = useState(false);

  return (
    <>
      <SettingsRow
        title={t("summary.title")}
        description={t.rich("summary.description", {
          link: (chunks) => <span>{chunks}</span>,
        })}
      >
        <Button variant="outline" className="rounded-full" onClick={() => setOpen(true)}>
          {words("manage")}
        </Button>
      </SettingsRow>
      <MemorySummaryDialog open={open} onClose={() => setOpen(false)} />
    </>
  );
}
