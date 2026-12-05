export interface ExportTable {
  headers: string[];
  rows: (string | number | null)[][];
}

const cell = (value: string | number | null) => (value === null ? "" : String(value));

const escapeCsv = (value: string | number | null) => {
  const text = cell(value);
  return /[";\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
};

export function toCsv(table: ExportTable): string {
  const lines = [table.headers.map(escapeCsv).join(";"), ...table.rows.map((row) => row.map(escapeCsv).join(";"))];
  return `\uFEFF${lines.join("\r\n")}`;
}

const escapeMarkdown = (value: string | number | null) => cell(value).replaceAll("|", "\\|").replaceAll("\n", " ");

export function toMarkdown(table: ExportTable): string {
  const head = `| ${table.headers.map(escapeMarkdown).join(" | ")} |`;
  const divider = `| ${table.headers.map(() => "---").join(" | ")} |`;
  const rows = table.rows.map((row) => `| ${row.map(escapeMarkdown).join(" | ")} |`);
  return [head, divider, ...rows].join("\n");
}

// nosemgrep: javascript.audit.detect-replaceall-sanitization.detect-replaceall-sanitization
const escapeHtml = (value: string | number | null) =>
  cell(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");

/** An HTML table with an Excel MIME type: Excel and LibreOffice open it as a sheet. */
export function toExcelHtml(table: ExportTable, title: string): string {
  const head = table.headers.map((header) => `<th>${escapeHtml(header)}</th>`).join("");
  const body = table.rows
    .map((row) => `<tr>${row.map((value) => `<td>${escapeHtml(value)}</td>`).join("")}</tr>`)
    .join("");
  // nosemgrep: javascript.express.security.injection.raw-html-format.raw-html-format
  return `<html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title></head><body><table border="1"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></body></html>`;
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

/** Opens a print-ready page; the browser's "Save as PDF" makes the file. */
export function printTable(table: ExportTable, title: string) {
  const page = window.open("", "_blank", "noopener,noreferrer");
  if (!page) return;
  const head = table.headers.map((header) => `<th>${escapeHtml(header)}</th>`).join("");
  const body = table.rows
    .map((row) => `<tr>${row.map((value) => `<td>${escapeHtml(value)}</td>`).join("")}</tr>`)
    .join("");
  // nosemgrep: javascript.express.security.injection.raw-html-format.raw-html-format
  page.document.write(
    `<!doctype html><html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title><style>body{font:12px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:24px;color:#111}h1{font-size:18px;margin:0 0 16px}table{width:100%;border-collapse:collapse}th,td{border-bottom:1px solid #ddd;padding:6px 8px;text-align:left}th{background:#f4f4f5}</style></head><body><h1>${escapeHtml(title)}</h1><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></body></html>`,
  );
  page.document.close();
  page.focus();
  page.print();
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
