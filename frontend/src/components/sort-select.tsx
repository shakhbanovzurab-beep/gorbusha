import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

/** Общий выбор сортировки: одинаковый вид во всех каталогах, различаются только варианты и ширина. */
export function SortSelect<T extends string>({
  value,
  onChange,
  options,
  className,
  label = "Сортировка",
}: {
  value: T;
  onChange: (value: T) => void;
  options: Record<string, string>;
  className?: string;
  label?: string;
}) {
  return (
    <Select value={value} onValueChange={(next) => onChange(next as T)}>
      <SelectTrigger className={className} aria-label={label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          {Object.entries(options).map(([key, optionLabel]) => (
            <SelectItem key={key} value={key}>
              {optionLabel}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}
