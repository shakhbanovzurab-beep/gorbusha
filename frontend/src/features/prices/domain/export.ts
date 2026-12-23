import { csvCell } from "@/lib/csv-cell";

export interface ExportTable {
  headers: string[];
  rows: (string | number | null)[][];
}

const cell = (value: string | number | null) => (value === null ? "" : String(value));

export function toCsv(table: ExportTable): string {
  const lines = [table.headers.map(csvCell).join(";"), ...table.rows.map((row) => row.map(csvCell).join(";"))];
  return `\uFEFF${lines.join("\r\n")}`;
}

const escapeMarkdown = (value: string | number | null) => cell(value).replaceAll("|", "\\|").replaceAll("\n", " ");

export function toMarkdown(table: ExportTable): string {
  const head = `| ${table.headers.map(escapeMarkdown).join(" | ")} |`;
  const divider = `| ${table.headers.map(() => "---").join(" | ")} |`;
  const rows = table.rows.map((row) => `| ${row.map(escapeMarkdown).join(" | ")} |`);
  return [head, divider, ...rows].join("\n");
}

export function downloadBytes(filename: string, content: Uint8Array, type: string) {
  const copy = new Uint8Array(content);
  const blob = new Blob([copy.buffer], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function downloadFile(filename: string, content: string, type: string) {
  downloadBytes(filename, new TextEncoder().encode(content), type);
}

export function downloadBlob(filename: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function safeFilename(name: string): string {
  return (
    name
      .trim()
      .replace(/[\\/:*?"<>|]+/g, "-")
      .replace(/\s+/g, " ")
      .slice(0, 80) || "products"
  );
}
