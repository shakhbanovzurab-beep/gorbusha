import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import type { Opportunity } from "../model/catalog-analytics";
import { money } from "./format";

export function OpportunityTable({ data }: { data: Opportunity[] }) {
  return (
    <div className="max-h-72 overflow-auto rounded-lg border">
      <Table>
        <TableHeader>
          <TableRow className="bg-muted/40">
            <TableHead className="px-3">Товар</TableHead>
            <TableHead className="px-3 text-end">Лучшая</TableHead>
            <TableHead className="px-3 text-end">Максимум</TableHead>
            <TableHead className="px-3 text-end">Экономия</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.map((item) => (
            <TableRow key={item.name}>
              <TableCell className="max-w-56 truncate px-3" title={item.name}>
                {item.name}
              </TableCell>
              <TableCell className="px-3 text-end tabular-nums">{money(item.best)}</TableCell>
              <TableCell className="px-3 text-end text-muted-foreground tabular-nums">{money(item.highest)}</TableCell>
              <TableCell className="px-3 text-end font-medium text-emerald-600 tabular-nums">
                {money(item.spread)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
