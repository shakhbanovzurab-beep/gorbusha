"use client";

import { FieldLegend, FieldSet } from "@/components/ui/field";

import type { PlanTextKey } from "../domain/plan-form-values";
import { TextField } from "./form-field";

type TextProps = (key: PlanTextKey) => {
  id: string;
  value: string;
  error: string | undefined;
  disabled: boolean;
  onChange: (event: { target: { value: string } }) => void;
};

/** The plan's limits: empty means unlimited, zero means unavailable. */
export function PlanLimitsFields({ text }: { text: TextProps }) {
  return (
    <FieldSet>
      <FieldLegend>Лимиты</FieldLegend>
      <p className="-mt-2 text-muted-foreground text-sm">Пустое поле — без ограничений, 0 — недоступно.</p>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <TextField
          label="Минуты встреч в месяц"
          inputMode="numeric"
          description="Когда минуты закончатся, встречи остановятся до следующего месяца."
          {...text("meeting_minutes_per_month")}
        />
        <TextField label="File Manager, ГБ" inputMode="numeric" {...text("file_manager_gb")} />
        <TextField
          label="База знаний, МБ"
          inputMode="numeric"
          description="1024 МБ показываются как 1 ГБ."
          {...text("knowledge_base_mb")}
        />
        <TextField
          label="Участников в звонке"
          inputMode="numeric"
          description="Пустое поле — потолок платформы (50)."
          {...text("room_participants")}
        />
      </div>
    </FieldSet>
  );
}
