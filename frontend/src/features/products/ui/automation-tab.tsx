"use client";

import { useEffect, useState } from "react";

import { Loader2, Play } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";

import {
  type AutomationPatch,
  type AutomationRun,
  type AutomationSettings,
  listAutomationRuns,
  readAutomation,
  runAutomation,
  updateAutomation,
} from "../model/automation-api";
import { AutomationHistory } from "./automation-history";
import { AutomationSettingsPanel } from "./automation-settings";

/** Automation settings, a manual run and its history, all stored in the account. */
export function AutomationTab() {
  const [settings, setSettings] = useState<AutomationSettings | null>(null);
  const [runs, setRuns] = useState<AutomationRun[]>([]);
  const [busy, setBusy] = useState(false);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    let active = true;
    void Promise.all([readAutomation(), listAutomationRuns()])
      .then(([next, history]) => {
        if (!active) return;
        setSettings(next);
        setRuns(history);
      })
      .catch(() => {
        if (active) toast.error("Не удалось загрузить автоматизацию");
      });
    return () => {
      active = false;
    };
  }, []);

  const save = (patch: AutomationPatch) => {
    setBusy(true);
    void updateAutomation(patch)
      .then((next) => setSettings(next))
      .catch((error: unknown) => toast.error("Не удалось сохранить настройку", { description: String(error) }))
      .finally(() => setBusy(false));
  };

  const runNow = () => {
    setRunning(true);
    void runAutomation()
      .then((run) => {
        setRuns((current) => [run, ...current]);
        toast.success("Пересчёт запущен");
      })
      .catch((error: unknown) => toast.error("Не удалось запустить пересчёт", { description: String(error) }))
      .finally(() => setRunning(false));
  };

  if (!settings) {
    return (
      <div className="flex items-center gap-2 rounded-xl border bg-card p-4 text-muted-foreground text-sm">
        <Loader2 className="size-4 animate-spin" />
        Загружаем настройки…
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 className="font-semibold text-lg">Автоматизация</h2>
          <p className="text-muted-foreground text-sm">
            Обновление прайсов, пересчёт цен и уведомления об изменениях — без ручных макросов.
          </p>
        </div>
        <Button type="button" size="sm" onClick={runNow} disabled={running}>
          {running ? <Loader2 className="animate-spin" /> : <Play />}
          Запустить сейчас
        </Button>
      </div>

      <AutomationSettingsPanel settings={settings} busy={busy} onSave={save} />
      <AutomationHistory runs={runs} />
    </div>
  );
}
