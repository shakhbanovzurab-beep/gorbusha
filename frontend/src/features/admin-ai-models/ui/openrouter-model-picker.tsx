"use client";

import { useState } from "react";

import { Check, ChevronsUpDown } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import type { PickerSource } from "../domain/contract";
import { formatInteger } from "../domain/format";
import { usePickerModels } from "../model/role-models";

type OpenRouterModelPickerProps = {
  id: string;
  label: string;
  source: PickerSource;
  // Что выбрано сейчас: id модели в OpenRouter и её имя; null — ничего.
  selected: { openrouterId: string; name: string } | null;
  // Основная и запасная модели Leo обязаны читать изображения: остальные видны, но не выбираются.
  needsVision?: boolean;
  // Подпись пункта «ничего» (запасная модель): без неё выбрать «ничего» нельзя.
  noneLabel?: string;
  disabled?: boolean;
  onPick: (openrouterId: string | null) => void;
};

/** Выбор модели из списка OpenRouter с поиском по имени и id. */
export function OpenRouterModelPicker({
  id,
  label,
  source,
  selected,
  needsVision = false,
  noneLabel,
  disabled = false,
  onPick,
}: OpenRouterModelPickerProps) {
  const [open, setOpen] = useState(false);
  const listed = usePickerModels(source, open);
  const pick = (value: string | null) => {
    setOpen(false);
    if (value !== (selected?.openrouterId ?? null)) onPick(value);
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          id={id}
          type="button"
          variant="outline"
          role="combobox"
          aria-expanded={open}
          aria-label={label}
          disabled={disabled}
          className="w-full justify-between font-normal"
        >
          <span className="truncate">{selected?.name ?? noneLabel ?? "Не выбрана"}</span>
          <ChevronsUpDown aria-hidden="true" className="opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        className="w-(--radix-popover-trigger-width) min-w-[min(20rem,calc(100vw-2rem))] max-w-[calc(100vw-2rem)] p-0"
      >
        <Command>
          <CommandInput placeholder="Поиск по названию или id" />
          <CommandList>
            <CommandEmpty>
              {listed.isPending ? "Загружаем список OpenRouter…" : null}
              {listed.isError ? "OpenRouter не ответил. Попробуйте позже." : null}
              {listed.isSuccess ? "Ничего не найдено." : null}
            </CommandEmpty>
            <CommandGroup>
              {noneLabel ? (
                <CommandItem value="—" onSelect={() => pick(null)}>
                  <Check aria-hidden="true" className={selected ? "opacity-0" : undefined} />
                  {noneLabel}
                </CommandItem>
              ) : null}
              {(listed.data ?? []).map((model) => {
                const blocked = needsVision && !model.vision;
                return (
                  <CommandItem
                    key={model.openrouter_id}
                    value={`${model.name} ${model.openrouter_id}`}
                    disabled={blocked}
                    onSelect={() => pick(model.openrouter_id)}
                    className="items-start"
                  >
                    <Check
                      aria-hidden="true"
                      className={model.openrouter_id === selected?.openrouterId ? "mt-0.5" : "mt-0.5 opacity-0"}
                    />
                    <span className="flex min-w-0 flex-col gap-0.5">
                      <span className="truncate">{model.name}</span>
                      <span className="truncate text-muted-foreground text-xs">
                        {model.openrouter_id} · контекст {formatInteger(model.context_length)}
                        {blocked ? " · не читает изображения" : ""}
                      </span>
                    </span>
                  </CommandItem>
                );
              })}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
