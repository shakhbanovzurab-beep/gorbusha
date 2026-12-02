import { cn } from "cn";
import { ArrowRight, ArrowUpRight, Building2, Check, Store } from "lucide-react";

import { Button } from "@/components/ui/button";

import type { Kind } from "../model/registration-state";
import type { Translate } from "./register-step-meta";

const KINDS = [
  { id: "supplier", icon: Building2 },
  { id: "store", icon: Store },
] as const;

export function RoleStep({
  kind,
  onPick,
  onNext,
  t,
}: {
  kind: Kind | null;
  onPick: (kind: Kind) => void;
  onNext: () => void;
  t: Translate;
}) {
  return (
    <div className="mt-8">
      <div className="grid gap-3 sm:grid-cols-2">
        {KINDS.map(({ id, icon: Icon }) => {
          const selected = kind === id;
          return (
            <button
              key={id}
              type="button"
              aria-pressed={selected}
              onClick={() => onPick(id)}
              className={cn(
                "group relative flex min-h-[11rem] flex-col rounded-[1.6rem] border p-5 text-start transition-all duration-300 focus-visible:outline-2 focus-visible:outline-foreground focus-visible:outline-offset-2",
                selected
                  ? "border-foreground bg-foreground text-background"
                  : "border-border bg-card/60 hover:-translate-y-1 hover:border-foreground/35 hover:bg-card",
              )}
            >
              <span
                className={cn(
                  "grid size-11 place-items-center rounded-full transition-colors",
                  selected ? "bg-background text-foreground" : "bg-foreground text-background",
                )}
              >
                <Icon className="size-5" aria-hidden="true" />
              </span>
              <ArrowUpRight
                aria-hidden="true"
                className={cn(
                  "absolute end-4 top-4 size-4 transition-transform duration-300 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 rtl:-scale-x-100",
                  selected ? "text-background" : "text-muted-foreground",
                )}
              />
              <span className="mt-auto pt-8 font-semibold text-lg tracking-tight">{t(`role.${id}`)}</span>
              <span className={cn("mt-1 text-sm", selected ? "text-background/55" : "text-muted-foreground")}>
                {t(`role.${id}Hint`)}
              </span>
              <span
                className={cn(
                  "absolute end-5 bottom-5 grid size-6 place-items-center rounded-full border transition-colors",
                  selected ? "border-background bg-background text-foreground" : "border-border text-transparent",
                )}
              >
                <Check className="size-3.5" aria-hidden="true" />
              </span>
            </button>
          );
        })}
      </div>
      <Button size="lg" className="mt-5 h-12 w-full rounded-full text-sm" disabled={kind === null} onClick={onNext}>
        {t("role.next")}
        <ArrowRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />
      </Button>
    </div>
  );
}
