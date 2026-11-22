import { ListFilter } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import { EMPTY_REVENUE_FILTERS, type RevenueFilters } from "../model/revenue";
import { REVENUE_DEPARTMENTS, REVENUE_DIRECTIONS, REVENUE_EMPLOYEES } from "../model/revenue-demo";

const toggle = (list: string[], id: string) => (list.includes(id) ? list.filter((item) => item !== id) : [...list, id]);

/** Revenue filters: employees, departments and directions, applied together. */
export function RevenueFiltersButton({
  filters,
  onChange,
}: {
  filters: RevenueFilters;
  onChange: (filters: RevenueFilters) => void;
}) {
  const count = filters.employees.length + filters.departments.length + filters.directions.length;

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button type="button" variant="outline">
          <ListFilter />
          Фильтры
          {count > 0 ? <Badge variant="secondary">{count}</Badge> : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="max-h-[70vh] w-72 overflow-y-auto p-4">
        <div className="flex flex-col gap-4">
          <FilterGroup title="Сотрудники">
            {REVENUE_EMPLOYEES.map((employee) => (
              <FilterCheck
                key={employee.id}
                label={employee.name}
                checked={filters.employees.includes(employee.id)}
                onToggle={() => onChange({ ...filters, employees: toggle(filters.employees, employee.id) })}
              />
            ))}
          </FilterGroup>
          <FilterGroup title="Отделы">
            {REVENUE_DEPARTMENTS.map((department) => (
              <FilterCheck
                key={department.id}
                label={department.name}
                checked={filters.departments.includes(department.id)}
                onToggle={() => onChange({ ...filters, departments: toggle(filters.departments, department.id) })}
              />
            ))}
          </FilterGroup>
          <FilterGroup title="Направления">
            {REVENUE_DIRECTIONS.map((direction) => (
              <FilterCheck
                key={direction.id}
                label={direction.name}
                checked={filters.directions.includes(direction.id)}
                onToggle={() => onChange({ ...filters, directions: toggle(filters.directions, direction.id) })}
              />
            ))}
          </FilterGroup>
          <Button type="button" variant="outline" size="sm" onClick={() => onChange(EMPTY_REVENUE_FILTERS)}>
            Сбросить
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}

function FilterGroup({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <p className="font-medium text-muted-foreground text-xs">{title}</p>
      {children}
    </div>
  );
}

function FilterCheck({ label, checked, onToggle }: { label: string; checked: boolean; onToggle: () => void }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <Checkbox checked={checked} onCheckedChange={onToggle} />
      {label}
    </label>
  );
}
