"use client";

import { toast } from "sonner";

import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";

import type { AutomationPatch, AutomationSettings } from "../model/automation-api";

const SCHEDULES = [
  { value: "off", label: "Выключено" },
  { value: "hourly", label: "Каждый час" },
  { value: "daily", label: "Каждый день в 09:00" },
  { value: "weekly", label: "Раз в неделю" },
];

/** The toggles that decide what a recalculation does and when it runs. */
export function AutomationSettingsPanel({
  settings,
  busy,
  onSave,
}: {
  settings: AutomationSettings;
  busy: boolean;
  onSave: (patch: AutomationPatch) => void;
}) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="flex flex-col rounded-xl border bg-card p-4">
        <h3 className="font-medium text-sm">Обновление</h3>
        <div className="mt-2 flex flex-col divide-y">
          <AutomationRow
            label="Автообновление прайсов"
            hint="Недоступно: пока нет источника, который можно обновлять по расписанию."
            checked={settings.auto_update}
            onChange={() => toast.info("Автообновление появится, когда будет источник прайсов")}
            disabled
          />
          <div className="flex items-center justify-between gap-4 py-3">
            <div className="flex flex-col gap-0.5">
              <span className="font-medium text-sm">Расписание</span>
              <span className="text-muted-foreground text-xs">Когда запускать обработку.</span>
            </div>
            <Select value={settings.schedule} onValueChange={(schedule) => onSave({ schedule })} disabled={busy}>
              <SelectTrigger className="w-52" size="sm" aria-label="Расписание обработки">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {SCHEDULES.map((schedule) => (
                    <SelectItem key={schedule.value} value={schedule.value}>
                      {schedule.label}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
          <AutomationRow
            label="Пересчитывать цены"
            hint="При изменении правил наценки продажная цена обновляется сразу."
            checked={settings.recalc}
            onChange={(recalc) => onSave({ recalc })}
            disabled={busy}
          />
          <AutomationRow
            label="Правила для новых товаров"
            hint="Наценка применяется к товарам из свежих прайсов автоматически."
            checked={settings.new_items}
            onChange={(new_items) => onSave({ new_items })}
            disabled={busy}
          />
        </div>
      </section>

      <section className="flex flex-col rounded-xl border bg-card p-4">
        <h3 className="font-medium text-sm">Уведомления</h3>
        <div className="mt-2 flex flex-col divide-y">
          <AutomationRow
            label="Изменения цен"
            hint="Сообщать, когда закупка у поставщика изменилась."
            checked={settings.notify}
            onChange={(notify) => onSave({ notify })}
            disabled={busy}
          />
          <div className="flex items-center justify-between gap-4 py-3">
            <div className="flex flex-col gap-0.5">
              <span className="font-medium text-sm">Порог изменения</span>
              <span className="text-muted-foreground text-xs">Не беспокоить из-за мелких колебаний.</span>
            </div>
            <div className="flex items-center gap-1.5">
              <Input
                type="number"
                min={0}
                max={100}
                defaultValue={settings.threshold}
                disabled={!settings.notify || busy}
                className="w-16 text-end"
                aria-label="Порог изменения цены, %"
                onBlur={(event) => {
                  const threshold = Number(event.target.value);
                  if (!Number.isFinite(threshold) || threshold === settings.threshold) return;
                  onSave({ threshold });
                }}
              />
              <span className="text-muted-foreground text-sm">%</span>
            </div>
          </div>
          <AutomationRow
            label="Новые поставщики"
            hint="Сообщать, когда в прайсе появился новый поставщик."
            checked={settings.notify_new_vendors}
            onChange={(notify_new_vendors) => onSave({ notify_new_vendors })}
            disabled={busy}
          />
        </div>
      </section>
    </div>
  );
}

function AutomationRow({
  label,
  hint,
  checked,
  onChange,
  disabled,
}: {
  label: string;
  hint: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <div className="flex items-center justify-between gap-4 py-3">
      <div className="flex flex-col gap-0.5">
        <span className="font-medium text-sm">{label}</span>
        <span className="text-muted-foreground text-xs">{hint}</span>
      </div>
      <Switch checked={checked} onCheckedChange={onChange} aria-label={label} disabled={disabled} />
    </div>
  );
}
