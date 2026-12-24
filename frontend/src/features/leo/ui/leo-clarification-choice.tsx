"use client";

import { useId } from "react";

import { Checkbox } from "@/components/ui/checkbox";

/** Вариант ответа: флажок, когда подходят несколько, и переключатель, когда верен один. */
export function ClarificationChoice({
  option,
  name,
  multiple,
  checked,
  onChoose,
}: {
  readonly option: string;
  readonly name: string;
  readonly multiple: boolean;
  readonly checked: boolean;
  readonly onChoose: () => void;
}) {
  const id = useId();
  return (
    <div className="flex items-center gap-2">
      {multiple ? (
        <Checkbox id={id} checked={checked} onCheckedChange={onChoose} />
      ) : (
        <input
          id={id}
          type="radio"
          name={name}
          value={option}
          checked={checked}
          onChange={onChoose}
          className="cursor-pointer accent-primary"
        />
      )}
      <label htmlFor={id} dir="auto" className="min-w-0 flex-1 cursor-pointer">
        {option}
      </label>
    </div>
  );
}
