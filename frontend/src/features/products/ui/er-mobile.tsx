import { ArrowRight } from "lucide-react";

import { CATALOG_RELATIONS, CATALOG_SCHEMA } from "../domain/schema";
import { SQL_VIEW, TABLE_TITLES } from "../domain/schema-words";
import { ErTableCard, ErViewCard } from "./er-card";

const KIND_LABEL = { "one-to-many": "1:N", "one-to-one": "1:1", "many-to-many": "M:N" } as const;

/** Та же ER-схема для узкого экрана: карточки таблиц столбцом и список связей. */
export function ErMobileView() {
  return (
    <div className="flex flex-col gap-6 p-4 sm:p-5">
      <section className="flex flex-col gap-3">
        <h2 className="font-medium text-sm">Таблицы и представление</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {CATALOG_SCHEMA.map((table) => (
            <ErTableCard key={table.name} table={table} />
          ))}
          <ErViewCard />
        </div>
      </section>

      <section className="flex flex-col gap-2">
        <h2 className="font-medium text-sm">Связи</h2>
        <ul className="flex flex-col divide-y rounded-xl border bg-card text-sm">
          {CATALOG_RELATIONS.map((relation) => (
            <li key={`${relation.from}:${relation.to}`} className="flex flex-col gap-1 p-3">
              <span className="flex flex-wrap items-center gap-1.5 font-mono text-xs">
                <span className="break-all">{relation.from}</span>
                <ArrowRight className="size-3.5 shrink-0 text-muted-foreground rtl:-scale-x-100" aria-hidden="true" />
                <span className="break-all">{relation.to}</span>
              </span>
              <span className="text-muted-foreground text-xs">
                {KIND_LABEL[relation.kind]} · {relation.label} · {TABLE_TITLES[relation.to] ?? SQL_VIEW.title}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
