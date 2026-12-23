import { csvCell } from "@/lib/csv-cell";

/** A tiny client-side CSV export for the dashboard tables. */
export function downloadCsv(name: string, headers: string[], rows: (string | number | null)[][]) {
  const body = [headers, ...rows].map((row) => row.map(csvCell).join(";")).join("\n");
  const blob = new Blob([`\ufeff${body}\n`], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}
