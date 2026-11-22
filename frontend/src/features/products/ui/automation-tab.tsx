"use client";

import { useState } from "react";

import { CheckCircle2, Clock, Play } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";

import { shortDate } from "./format";

interface Run {
  id: string;
  at: string;
  action: string;
  ok: boolean;
}

const SEED_RUNS: Run[] = [
  { id: "run-1", at: new Date(Date.now() - 3 * 3_600_000).toISOString(), action: "Обновление прайсов", ok: true },
  {
    id: "run-2",
    at: new Date(Date.now() - 27 * 3_600_000).toISOString(),
    action: "Пересчёт цен и уведомления",
    ok: true,
  },
  {
    id: "run-3",
    at: new Date(Date.now() - 51 * 3_600_000).toISOString(),
    action: "Применение правил к новым товарам",
    ok: true,
  },
];

/** Automation, as a demo of the rules a backend worker would run: schedules, recalculation and alerts. */
export function AutomationTab() {
  const [schedule, setSchedule] = useState("daily");
  const [autoUpdate, setAutoUpdate] = useState(true);
  const [recalc, setRecalc] = useState(true);
  const [newItems, setNewItems] = useState(true);
  const [notify, setNotify] = useState(true);
  const [newSuppliers, setNewSuppliers] = useState(true);
  const [threshold, setThreshold] = useState("5");
  const [runs, setRuns] = useState<Run[]>(SEED_RUNS);

  const runNow = () => {
    setRuns((previous) => [
      {
        id: crypto.randomUUID(),
        at: new Date().toISOString(),
        action: "Полный цикл: прайсы, наценки, уведомления",
        ok: true,
      },
      ...previous,
    ]);
    toast.success("Цикл обработки запущен");
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 className="font-semibold text-lg">Автоматизация</h2>
          <p className="text-muted-foreground text-sm">
            Обновление прайсов, пересчёт цен и уведомления об изменениях — без ручных макросов.
          </p>
        </div>
        <Button type="button" size="sm" onClick={runNow}>
          <Play />
          Запустить сейчас
        </Button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="flex flex-col rounded-xl border bg-card p-4">
          <h3 className="font-medium text-sm">Обновление</h3>
          <div className="mt-2 flex flex-col divide-y">
            <AutomationRow
              label="Автообновление прайсов"
              hint="Файлы поставщиков перечитываются по расписанию."
              checked={autoUpdate}
              onChange={setAutoUpdate}
            />
            <div className="flex items-center justify-between gap-4 py-3">
              <div className="flex flex-col gap-0.5">
                <span className="font-medium text-sm">Расписание</span>
                <span className="text-muted-foreground text-xs">Когда запускать обработку.</span>
              </div>
              <Select value={schedule} onValueChange={setSchedule} disabled={!autoUpdate}>
                <SelectTrigger className="w-52" size="sm">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    <SelectItem value="daily">Каждый день в 09:00</SelectItem>
                    <SelectItem value="six">Каждые 6 часов</SelectItem>
                    <SelectItem value="manual">Вручную</SelectItem>
                  </SelectGroup>
                </SelectContent>
              </Select>
            </div>
            <AutomationRow
              label="Пересчитывать цены"
              hint="При изменении правил наценки продажная цена обновляется сразу."
              checked={recalc}
              onChange={setRecalc}
            />
            <AutomationRow
              label="Правила для новых товаров"
              hint="Наценка применяется к товарам из свежих прайсов автоматически."
              checked={newItems}
              onChange={setNewItems}
            />
          </div>
        </section>

        <section className="flex flex-col rounded-xl border bg-card p-4">
          <h3 className="font-medium text-sm">Уведомления</h3>
          <div className="mt-2 flex flex-col divide-y">
            <AutomationRow
              label="Изменения цен"
              hint="Сообщать, когда закупка у поставщика изменилась."
              checked={notify}
              onChange={setNotify}
            />
            <div className="flex items-center justify-between gap-4 py-3">
              <div className="flex flex-col gap-0.5">
                <span className="font-medium text-sm">Порог изменения</span>
                <span className="text-muted-foreground text-xs">Не беспокоить из-за мелких колебаний.</span>
              </div>
              <div className="flex items-center gap-1.5">
                <Input
                  type="number"
                  value={threshold}
                  onChange={(event) => setThreshold(event.target.value)}
                  disabled={!notify}
                  className="w-16 text-end"
                  aria-label="Порог изменения цены, %"
                />
                <span className="text-muted-foreground text-sm">%</span>
              </div>
            </div>
            <AutomationRow
              label="Новые поставщики"
              hint="Сообщать, когда в прайсе появился новый поставщик."
              checked={newSuppliers}
              onChange={setNewSuppliers}
            />
          </div>
        </section>
      </div>

      <section className="flex flex-col rounded-xl border bg-card">
        <div className="flex items-center justify-between gap-3 border-b px-4 py-3">
          <h3 className="font-medium text-sm">История запусков</h3>
          <span className="text-muted-foreground text-xs">Демо</span>
        </div>
        <ul className="divide-y">
          {runs.map((run) => (
            <li key={run.id} className="flex items-center gap-3 px-4 py-3 text-sm">
              {run.ok ? (
                <CheckCircle2 className="size-4 text-emerald-600" aria-hidden="true" />
              ) : (
                <Clock className="size-4 text-muted-foreground" aria-hidden="true" />
              )}
              <span className="min-w-0 flex-1 truncate">{run.action}</span>
              <span className="text-muted-foreground text-xs">{shortDate(run.at)}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function AutomationRow({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string;
  hint: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <div className="flex items-center justify-between gap-4 py-3">
      <div className="flex flex-col gap-0.5">
        <span className="font-medium text-sm">{label}</span>
        <span className="text-muted-foreground text-xs">{hint}</span>
      </div>
      <Switch checked={checked} onCheckedChange={onChange} aria-label={label} />
    </div>
  );
}
