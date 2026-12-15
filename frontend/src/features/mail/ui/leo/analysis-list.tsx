import { cn } from "cn";

/** Раздел разбора Leo: заголовок и пункты; пустой раздел не показывается. */
export function AnalysisList({ title, items, tone }: { title: string; items: string[]; tone?: "warning" }) {
  if (items.length === 0) return null;
  return (
    <section className="flex flex-col gap-1">
      <h3 className={cn("font-medium text-sm", tone === "warning" && "text-destructive")}>{title}</h3>
      <ul className="list-disc ps-5 text-sm">
        {items.map((item) => (
          <li key={item} dir="auto">
            {item}
          </li>
        ))}
      </ul>
    </section>
  );
}
