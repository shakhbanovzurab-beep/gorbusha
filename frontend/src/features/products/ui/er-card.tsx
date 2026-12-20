import type { SchemaColumn, SchemaTable } from "../domain/schema";
import { FIELD_WORDS, SQL_VIEW, TABLE_TITLES } from "../domain/schema-words";

function KeyBadge({ column }: { column: SchemaColumn }) {
  if (!column.key) return null;
  return (
    <span className="rounded border bg-muted px-1 py-px font-semibold text-[9px] text-muted-foreground uppercase tracking-wide">
      {column.key}
    </span>
  );
}

/** One storage table as a card: name, Russian meaning and every field. */
export function ErTableCard({ table }: { table: SchemaTable }) {
  return (
    <article
      data-er-table={table.name}
      className="relative z-10 w-full overflow-hidden rounded-xl border bg-card shadow-sm xl:w-[20rem]"
    >
      <header className="border-b bg-muted/50 px-3 py-2">
        <h3 className="font-mono font-semibold text-sm">{table.name}</h3>
        <p className="text-muted-foreground text-xs">{TABLE_TITLES[table.name] ?? ""}</p>
      </header>
      <ul className="divide-y">
        {table.columns.map((column) => (
          <li key={column.name} className="flex items-start justify-between gap-2 px-3 py-1.5">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-mono text-xs">{column.name}</span>
                <KeyBadge column={column} />
              </div>
              <p className="text-muted-foreground text-[11px] leading-4">
                {FIELD_WORDS[table.name]?.[column.name] ?? ""}
              </p>
            </div>
            <span className="mt-0.5 shrink-0 font-mono text-[10px] text-muted-foreground/70">{column.type}</span>
          </li>
        ))}
      </ul>
    </article>
  );
}

/** The SQL view the console reads; not a table, so it is drawn apart and dashed. */
export function ErViewCard() {
  return (
    <article
      data-er-table={SQL_VIEW.name}
      className="relative z-10 w-full overflow-hidden rounded-xl border-2 border-dashed bg-card shadow-sm xl:w-[20rem]"
    >
      <header className="border-b border-dashed bg-muted/30 px-3 py-2">
        <div className="flex items-center justify-between gap-2">
          <h3 className="font-mono font-semibold text-sm">{SQL_VIEW.name}</h3>
          <span className="rounded border bg-background px-1.5 py-px text-[9px] uppercase tracking-wide">view</span>
        </div>
        <p className="text-muted-foreground text-xs">{SQL_VIEW.title}</p>
      </header>
      <ul className="divide-y">
        {SQL_VIEW.columns.map(([name, type, description]) => (
          <li key={name} className="flex items-start justify-between gap-2 px-3 py-1.5">
            <div className="min-w-0">
              <span className="font-mono text-xs">{name}</span>
              <p className="text-muted-foreground text-[11px] leading-4">{description}</p>
            </div>
            <span className="mt-0.5 shrink-0 font-mono text-[10px] text-muted-foreground/70">{type}</span>
          </li>
        ))}
      </ul>
      <p className="border-t border-dashed px-3 py-2 text-muted-foreground text-[11px] leading-4">
        {SQL_VIEW.description}
      </p>
    </article>
  );
}
