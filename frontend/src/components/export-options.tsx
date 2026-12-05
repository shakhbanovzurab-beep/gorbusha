"use client";

import type { LucideIcon } from "lucide-react";

import { Checkbox } from "@/components/ui/checkbox";

export interface ExportFieldOption<T extends string> {
  key: T;
  label: string;
}

export interface ExportFormatOption<T extends string> {
  key: T;
  label: string;
  icon: LucideIcon;
}

export interface ExportScopeOption<T extends string> {
  key: T;
  label: string;
  disabled?: boolean;
}

/** The file-format tiles shared by the catalogue export dialogs. */
export function ExportFormatPicker<T extends string>({
  value,
  onChange,
  options,
}: {
  value: T;
  onChange: (value: T) => void;
  options: ExportFormatOption<T>[];
}) {
  return (
    <div className="flex gap-2">
      {options.map(({ key, label, icon: Icon }) => (
        <button
          key={key}
          type="button"
          onClick={() => onChange(key)}
          className={
            value === key
              ? "flex flex-1 flex-col items-center gap-1 rounded-lg border border-foreground/20 bg-muted/40 px-2 py-3 text-xs"
              : "flex flex-1 flex-col items-center gap-1 rounded-lg border px-2 py-3 text-muted-foreground text-xs hover:bg-muted/40"
          }
        >
          <Icon className="size-4" />
          {label}
        </button>
      ))}
    </div>
  );
}

/** The checkbox grid of exportable fields shared by the catalogue export dialogs. */
export function ExportFieldsPicker<T extends string>({
  fields,
  chosen,
  onToggle,
  idPrefix,
}: {
  fields: ExportFieldOption<T>[];
  chosen: Set<T>;
  onToggle: (key: T) => void;
  idPrefix: string;
}) {
  return (
    <div className="flex flex-col gap-2">
      <span className="font-medium text-xs">Поля</span>
      <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3">
        {fields.map((field) => (
          <label key={field.key} htmlFor={`${idPrefix}-${field.key}`} className="flex items-center gap-2 text-sm">
            <Checkbox
              id={`${idPrefix}-${field.key}`}
              checked={chosen.has(field.key)}
              onCheckedChange={() => onToggle(field.key)}
            />
            {field.label}
          </label>
        ))}
      </div>
    </div>
  );
}

/** The all / filtered / selected switch shared by the catalogue export dialogs. */
export function ExportScopePicker<T extends string>({
  value,
  onChange,
  options,
}: {
  value: T;
  onChange: (value: T) => void;
  options: ExportScopeOption<T>[];
}) {
  return (
    <div className="flex flex-col gap-2">
      <span className="font-medium text-xs">Что выгрузить</span>
      <div className="grid grid-cols-3 gap-1 rounded-lg bg-muted p-1">
        {options.map((option) => (
          <button
            key={option.key}
            type="button"
            disabled={option.disabled}
            onClick={() => onChange(option.key)}
            className={
              value === option.key
                ? "rounded-md bg-background px-2 py-1.5 font-medium text-sm shadow-xs"
                : "rounded-md px-2 py-1.5 text-muted-foreground text-sm hover:text-foreground disabled:opacity-40"
            }
          >
            {option.label}
          </button>
        ))}
      </div>
    </div>
  );
}
