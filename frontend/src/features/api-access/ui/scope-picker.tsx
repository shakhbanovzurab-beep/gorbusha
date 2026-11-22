import { Checkbox } from "@/components/ui/checkbox";

import type { ApiAccount, ApiScope } from "../domain/contract";
import { scopesFor } from "../domain/scopes";

/** Права ключа по группам: отмеченное попадёт в токен, остальное сервер отклонит. */
export function ScopePicker({
  account,
  value,
  onChange,
}: {
  account: ApiAccount;
  value: ApiScope[];
  onChange: (scopes: ApiScope[]) => void;
}) {
  const groups = new Map<string, ReturnType<typeof scopesFor>>();
  for (const scope of scopesFor(account)) {
    const list = groups.get(scope.group) ?? [];
    groups.set(scope.group, [...list, scope]);
  }

  const selected = new Set(value);
  const toggle = (scope: ApiScope) => {
    onChange(selected.has(scope) ? value.filter((item) => item !== scope) : [...value, scope]);
  };

  return (
    <div className="flex flex-col gap-3">
      {[...groups.entries()].map(([group, list]) => (
        <fieldset key={group} className="flex flex-col gap-2">
          <legend className="mb-1 font-medium text-muted-foreground text-xs uppercase tracking-wide">{group}</legend>
          {list.map((item) => (
            <div key={item.scope} className="flex items-start gap-2.5 rounded-md px-0.5 py-0.5 text-sm">
              <Checkbox
                checked={selected.has(item.scope)}
                onCheckedChange={() => toggle(item.scope)}
                aria-label={item.label}
                className="mt-0.5"
              />
              <button type="button" className="flex min-w-0 flex-col text-start" onClick={() => toggle(item.scope)}>
                <span>{item.label}</span>
                <span className="text-muted-foreground text-xs">{item.description}</span>
              </button>
            </div>
          ))}
        </fieldset>
      ))}
    </div>
  );
}
