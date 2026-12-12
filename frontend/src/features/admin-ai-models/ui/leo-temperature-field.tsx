"use client";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import type { RoleDefault } from "../domain/contract";
import { TEMPERATURE_MAX, TEMPERATURE_MIN, TEMPERATURE_STEP } from "../domain/temperature";
import { commitLeoTemperature, setLeoTemperature } from "../model/leo-temperature";

/**
 * Температура модели Leo. Значение уходит на сервер, когда поле теряет фокус или нажат Enter, — не на
 * каждое нажатие; пустое поле или «По умолчанию» возвращает встроенный 0.
 */
export function LeoTemperatureField({ current }: { current: RoleDefault | undefined }) {
  const stored = current?.temperature ?? null;

  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <Label htmlFor="leo-temperature" className="text-xs">
        Температура Leo
      </Label>
      <div className="flex items-center gap-2">
        <Input
          key={stored ?? "built-in"}
          id="leo-temperature"
          type="number"
          inputMode="decimal"
          min={TEMPERATURE_MIN}
          max={TEMPERATURE_MAX}
          step={TEMPERATURE_STEP}
          defaultValue={stored ?? ""}
          placeholder="0"
          disabled={current === undefined}
          aria-describedby="leo-temperature-hint"
          className="w-24 tabular-nums"
          onBlur={(event) => commitLeoTemperature(event.currentTarget.value, stored)}
          onKeyDown={(event) => {
            if (event.key === "Enter") event.currentTarget.blur();
          }}
        />
        {stored !== null ? (
          <Button type="button" variant="ghost" size="sm" onClick={() => void setLeoTemperature(null)}>
            По умолчанию
          </Button>
        ) : null}
      </div>
      <p id="leo-temperature-hint" className="text-muted-foreground text-xs">
        От 0 до 2. При 0 (по умолчанию) на одинаковый вопрос Leo отвечает одинаково; выше — разнообразнее и менее
        предсказуемо. Модель без поддержки температуры её не получает.
      </p>
    </div>
  );
}
